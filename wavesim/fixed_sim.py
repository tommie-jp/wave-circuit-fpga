"""Bit-accurate integer model of the adopted structure (R, C, L, sources and diodes).

Waves and states are integers. A part uses only add / subtract and right shifts:
its pin links are half of its port resistance, or (2**j - 0.5) times it for a
capacitor with no pin on ground. A diode looks its answer up in a table, with one
multiply for the straight line between two entries. A net uses one multiply per pin
by a constant coefficient, then a right shift.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np

from .diode import DiodeModel
from .float_sim import DEFAULT_DIODE_LINK_OHM, InputSignal, WaveNetwork
from .links import part_links
from .netlist import DEFAULT_SAMPLE_RATE_HZ, GROUND, Netlist, node_count

Rounding = Literal["floor", "nearest", "toward_zero"]
NetForm = Literal["sum", "difference"]

PART_SHIFT_BITS = 2  # divide by 4: valid only when link resistance = port resistance / 2
_MAX_CAPACITOR_LINK_SHIFT = 4
_NET_GUARD_BITS = 6  # the difference form keeps these below the LSB until its last shift
_MAX_INT64_BITS = 62


@dataclass(frozen=True)
class FixedFormat:
    """word_bits: signed word of waves and states. frac_bits: 1 V = 2**frac_bits.

    coef_bits: fraction bits of the unsigned net coefficients (17 fits an 18x18 signed multiplier).

    capacitor_link_shift (j): a capacitor with no pin on ground gets links of
    (2**j - 0.5) times its port resistance. 0 keeps the plain half; 2 is 3.5 times,
    "fix A" of docs/13. The part then multiplies by 2**(j+1) - 1 (a shift and a subtract)
    and shifts right by j + 2.

    net_form: how a net weighs its pins. "sum" multiplies every pin by its weight, all
    with ``coef_bits`` fraction bits, so a weight of 0.0005 keeps 6 significant bits of 17.
    "difference" starts from the pin with the largest weight and adds weight x (pin - that
    pin) for the others; each weight is then stored as a ``coef_bits``-bit number with its
    own shift and keeps all its bits however small it is. One multiplier fewer per net.

    diode_seen_bits: signed width of the voltage a diode sees and looks up (twice the
    difference of two waves, so it needs 2 bits more than a wave: 26 bits = +-32 V).
    diode_step_bits: the table has one entry every 2**diode_step_bits LSB (14 = 15.6 mV,
    4097 entries; 12 = 3.9 mV, 16385 entries).
    """

    word_bits: int = 24
    frac_bits: int = 20
    coef_bits: int = 17
    rounding: Rounding = "nearest"
    capacitor_link_shift: int = 0
    net_form: NetForm = "sum"
    diode_seen_bits: int = 26
    diode_step_bits: int = 14

    def __post_init__(self) -> None:
        if not 0 < self.frac_bits < self.word_bits:
            raise ValueError("need 0 < frac_bits < word_bits")
        if self.coef_bits <= 0 or self.word_bits + self.coef_bits + 4 > _MAX_INT64_BITS:
            raise ValueError("word_bits + coef_bits does not fit the int64 model")
        if not 0 <= self.capacitor_link_shift <= _MAX_CAPACITOR_LINK_SHIFT:
            raise ValueError(f"need 0 <= capacitor_link_shift <= {_MAX_CAPACITOR_LINK_SHIFT}")
        if self.net_form not in ("sum", "difference"):
            raise ValueError(f"unknown net_form: {self.net_form!r}")
        if not 0 < self.diode_step_bits < self.diode_seen_bits - 1:
            raise ValueError("need 0 < diode_step_bits < diode_seen_bits - 1")
        if self.diode_seen_bits + self.diode_step_bits > _MAX_INT64_BITS:
            raise ValueError("diode_seen_bits + diode_step_bits does not fit the int64 model")

    @property
    def capacitor_link_scale(self) -> float:
        """Link resistance / port resistance of a capacitor with no pin on ground."""
        return 2.0**self.capacitor_link_shift - 0.5


@dataclass(frozen=True)
class FixedResult:
    output: np.ndarray  # volts
    peak_magnitude: int  # largest |wave| or |state| seen, in LSB
    final_wave_magnitude: int  # largest |wave| after the last sample, in LSB
    diode_seen_magnitude: int = 0  # largest |voltage a diode saw|, in LSB

    @property
    def bits_used(self) -> float:
        return math.log2(self.peak_magnitude + 1) + 1.0

    def overflowed(self, fmt: FixedFormat) -> bool:
        return self.peak_magnitude >= 1 << (fmt.word_bits - 1)

    def diode_left_the_table(self, fmt: FixedFormat) -> bool:
        """A diode saw a voltage beyond its table and got the answer of the table's end."""
        return self.diode_seen_magnitude >= 1 << (fmt.diode_seen_bits - 1)


def shift_right(value: np.ndarray, bits: int, rounding: Rounding) -> np.ndarray:
    if rounding == "floor":
        return value >> bits
    if rounding == "nearest":
        return (value + (1 << (bits - 1))) >> bits
    if rounding == "toward_zero":
        return np.where(value >= 0, value >> bits, -((-value) >> bits))
    raise ValueError(f"unknown rounding: {rounding!r}")


def net_coefficients(network: WaveNetwork, coef_bits: int) -> np.ndarray:
    """Quantised net weights; on every net they sum to exactly 2**coef_bits."""
    one = 1 << coef_bits
    coefs = np.round(network.net_weights * one).astype(np.int64)
    for node in range(1, node_count(network.net) + 1):
        pins = np.argwhere(network.nodes == node)
        largest = max(pins, key=lambda pin: coefs[pin[0], pin[1]])
        coefs[largest[0], largest[1]] += one - sum(coefs[i, j] for i, j in pins)
    return coefs


def diode_table(model: DiodeModel, fmt: FixedFormat) -> np.ndarray:
    """What a diode sends to its nets, for the voltage it sees: entry k is for
    ``seen = k * 2**diode_step_bits - 2**(diode_seen_bits - 1)`` LSB.

    The diode's two links are 500 Ohm each, so it always sees 1 kOhm and its current
    depends on the seen voltage alone. An entry holds link resistance x current in LSB.
    Computed before synthesis; the FPGA only reads it.
    """
    one_volt = 1 << fmt.frac_bits
    span = 1 << (fmt.diode_seen_bits - 1)
    seen = np.arange(-span, span + 1, 1 << fmt.diode_step_bits)
    volts = [
        DEFAULT_DIODE_LINK_OHM
        * model.current_on_line(float(v) / one_volt, 2.0 * DEFAULT_DIODE_LINK_OHM)
        for v in seen
    ]
    return np.round(np.array(volts) * one_volt).astype(np.int64)


@dataclass(frozen=True)
class NetDifferences:
    """The weights of the "difference" net form.

    A net's voltage is the reference pin's value plus, for every other pin,
    ``mantissa * (pin - reference) >> shift``. The reference is the pin with the largest
    weight; its own weight is whatever the others leave, so the weights always add up
    to one without any correction.
    """

    reference_part: np.ndarray  # per node (index 0, ground, is unused)
    reference_pin: np.ndarray
    mantissa: np.ndarray  # per pin; 0 on the reference pins and on ground
    shift: np.ndarray  # per pin


def net_differences(network: WaveNetwork, coef_bits: int) -> NetDifferences:
    nodes = node_count(network.net) + 1
    reference_part, reference_pin = np.zeros(nodes, np.int64), np.zeros(nodes, np.int64)
    mantissa = np.zeros(network.nodes.shape, np.int64)
    shift = np.full(network.nodes.shape, coef_bits, np.int64)
    for node in range(1, nodes):
        pins = [tuple(pin) for pin in np.argwhere(network.nodes == node)]
        reference = max(pins, key=lambda pin: network.net_weights[pin])
        reference_part[node], reference_pin[node] = reference
        for pin in pins:
            if pin == reference:
                continue
            weight = float(network.net_weights[pin])
            # weight = mantissa / 2**shift with the mantissa's top bit set
            shift[pin] = coef_bits - 1 - math.floor(math.log2(weight))
            mantissa[pin] = round(weight * 2.0 ** int(shift[pin]))
    return NetDifferences(reference_part, reference_pin, mantissa, shift)


@dataclass(frozen=True)
class _Parts:
    """What the integer tick needs to know about the two-pin parts."""

    network: WaveNetwork
    coefs: np.ndarray
    differences: NetDifferences | None
    link_shift: np.ndarray  # j of every part (0 except capacitors with no pin on ground)
    is_diode: np.ndarray
    table: np.ndarray


def simulate_fixed(
    net: Netlist,
    input_signal: InputSignal,
    sample_count: int,
    ticks: int,
    observe_node: int,
    fmt: FixedFormat | None = None,
    cold_start: bool = False,
    sample_rate_hz: float = DEFAULT_SAMPLE_RATE_HZ,
    diode: DiodeModel | None = None,
) -> FixedResult:
    """``cold_start`` clears the waves at the start of every sample."""
    fmt = fmt if fmt is not None else FixedFormat()
    network = WaveNetwork(
        net,
        sample_rate_hz=sample_rate_hz,
        link_ohm=part_links(net, sample_rate_hz, fmt.capacitor_link_scale),
    )
    if network.transistors:
        raise ValueError("the fixed-point model does not handle transistors")
    is_v, is_c, is_l = (network.kinds == k for k in ("V", "C", "L"))
    is_diode = network.kinds == "D"
    ungrounded = (network.nodes != GROUND).all(axis=1)
    parts = _Parts(
        network,
        net_coefficients(network, fmt.coef_bits),
        net_differences(network, fmt.coef_bits) if fmt.net_form == "difference" else None,
        np.where(is_c & ungrounded, fmt.capacitor_link_shift, 0),
        is_diode,
        diode_table(diode if diode is not None else DiodeModel(), fmt)
        if is_diode.any()
        else np.zeros(2, np.int64),
    )
    one_volt = 1 << fmt.frac_bits
    waves = np.zeros((network.part_count, 2), np.int64)
    state = np.zeros(network.part_count, np.int64)
    output = np.zeros(sample_count)
    peak = seen_peak = 0
    for n in range(sample_count):
        value = input_signal(n)
        if not isinstance(value, (int, float)):
            raise ValueError("the fixed-point model takes one input voltage for every source")
        source = int(round(value * one_volt))
        sources = np.select([is_v, is_c, is_l], [source, state, -state], default=0)
        if cold_start:
            waves = np.zeros_like(waves)
        for _ in range(ticks):
            seen_peak = max(seen_peak, int(np.abs(_seen(waves))[is_diode].max(initial=0)))
            waves, node_v = _tick(parts, waves, sources, fmt)
        state = np.where(is_c | is_l, _next_state(parts, waves, sources, fmt), 0)
        output[n] = node_v[observe_node] / one_volt
        peak = max(peak, int(np.abs(waves).max()), int(np.abs(state).max()))
    return FixedResult(output, peak, int(np.abs(waves).max()), seen_peak)


def _seen(waves: np.ndarray) -> np.ndarray:
    """The voltage every part sees on its pins: twice the difference of its two waves."""
    return 2 * waves[:, 0] - 2 * waves[:, 1]


def _next_state(
    parts: _Parts, waves: np.ndarray, sources: np.ndarray, fmt: FixedFormat
) -> np.ndarray:
    """What a capacitor or inductor carries to the next sample.

    With links of half the port resistance this is the seen voltage itself; with
    links of (2**j - 0.5) times it, (2**j - 1) / 2**j of (seen - source) comes off.
    """
    seen = _seen(waves)
    j = parts.link_shift
    back = np.where(
        j > 0, shift_right((seen - sources) * ((1 << j) - 1), np.maximum(j, 1), fmt.rounding), 0
    )
    return seen - back


def _diode_answer(parts: _Parts, seen: np.ndarray, fmt: FixedFormat) -> np.ndarray:
    """Table entry below ``seen`` plus the straight line to the next one."""
    span = 1 << (fmt.diode_seen_bits - 1)
    offset = np.clip(seen, -span, span - 1) + span
    index = offset >> fmt.diode_step_bits
    part_of_step = offset & ((1 << fmt.diode_step_bits) - 1)
    low, high = parts.table[index], parts.table[index + 1]
    return low + shift_right((high - low) * part_of_step, fmt.diode_step_bits, fmt.rounding)


def _tick(
    parts: _Parts,
    waves: np.ndarray,
    sources: np.ndarray,
    fmt: FixedFormat,
) -> tuple[np.ndarray, np.ndarray]:
    network = parts.network
    seen = _seen(waves)
    j = parts.link_shift
    # link resistance x current: (seen - source) x (2**(j+1) - 1) / 2**(j+2); a quarter for j = 0
    drop = shift_right((seen - sources) * ((1 << (j + 1)) - 1), j + PART_SHIFT_BITS, fmt.rounding)
    if parts.is_diode.any():
        drop = np.where(
            parts.is_diode, _diode_answer(parts, np.where(parts.is_diode, seen, 0), fmt), drop
        )
    to_nets = np.stack([waves[:, 0] - drop, waves[:, 1] + drop], axis=1)
    node_v = _node_voltages(parts, 2 * to_nets, fmt)
    next_waves = np.where(network.is_ground, -to_nets, node_v[network.nodes] - to_nets)
    return next_waves, node_v


def _node_voltages(parts: _Parts, pin_values: np.ndarray, fmt: FixedFormat) -> np.ndarray:
    """The weighted mean of the pins of every net (index 0, ground, stays 0)."""
    network = parts.network
    sums = np.zeros(node_count(network.net) + 1, np.int64)
    if parts.differences is None:
        np.add.at(sums, network.nodes, parts.coefs * pin_values)
        return shift_right(sums, fmt.coef_bits, fmt.rounding)
    diff = parts.differences
    reference = pin_values[diff.reference_part, diff.reference_pin]
    reference[GROUND] = 0
    products = diff.mantissa * (pin_values - reference[network.nodes])
    np.add.at(sums, network.nodes, products >> (diff.shift - _NET_GUARD_BITS))
    return reference + shift_right(sums, _NET_GUARD_BITS, fmt.rounding)
