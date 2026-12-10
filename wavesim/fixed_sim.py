"""Bit-accurate integer model of the adopted structure (linear parts only).

Waves and states are integers. A part uses only add / subtract and a 2-bit
right shift (its pin links are half of its port resistance). A net uses one
multiply per pin by a constant coefficient, then a right shift.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np

from .float_sim import InputSignal, WaveNetwork
from .netlist import Netlist, node_count

Rounding = Literal["floor", "nearest", "toward_zero"]

PART_SHIFT_BITS = 2  # divide by 4: valid only when link resistance = port resistance / 2
_MAX_INT64_BITS = 62


@dataclass(frozen=True)
class FixedFormat:
    """word_bits: signed word of waves and states. frac_bits: 1 V = 2**frac_bits.

    coef_bits: fraction bits of the unsigned net coefficients (17 fits an 18x18 signed multiplier).
    """

    word_bits: int = 24
    frac_bits: int = 20
    coef_bits: int = 17
    rounding: Rounding = "nearest"

    def __post_init__(self) -> None:
        if not 0 < self.frac_bits < self.word_bits:
            raise ValueError("need 0 < frac_bits < word_bits")
        if self.coef_bits <= 0 or self.word_bits + self.coef_bits + 4 > _MAX_INT64_BITS:
            raise ValueError("word_bits + coef_bits does not fit the int64 model")


@dataclass(frozen=True)
class FixedResult:
    output: np.ndarray  # volts
    peak_magnitude: int  # largest |wave| or |state| seen, in LSB
    final_wave_magnitude: int  # largest |wave| after the last sample, in LSB

    @property
    def bits_used(self) -> float:
        return math.log2(self.peak_magnitude + 1) + 1.0

    def overflowed(self, fmt: FixedFormat) -> bool:
        return self.peak_magnitude >= 1 << (fmt.word_bits - 1)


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


def simulate_fixed(
    net: Netlist,
    input_signal: InputSignal,
    sample_count: int,
    ticks: int,
    observe_node: int,
    fmt: FixedFormat | None = None,
    cold_start: bool = False,
) -> FixedResult:
    """``cold_start`` clears the waves at the start of every sample."""
    fmt = fmt if fmt is not None else FixedFormat()
    network = WaveNetwork(net)  # default link scale 0.5, required by PART_SHIFT_BITS
    if network.diode_indices or network.transistors:
        raise ValueError("the fixed-point model handles linear parts only")
    coefs = net_coefficients(network, fmt.coef_bits)
    is_v, is_c, is_l = (network.kinds == k for k in ("V", "C", "L"))
    one_volt = 1 << fmt.frac_bits
    waves = np.zeros((network.part_count, 2), np.int64)
    state = np.zeros(network.part_count, np.int64)
    output = np.zeros(sample_count)
    peak = 0
    for n in range(sample_count):
        value = input_signal(n)
        if not isinstance(value, (int, float)):
            raise ValueError("the fixed-point model takes one input voltage for every source")
        source = int(round(value * one_volt))
        sources = np.select([is_v, is_c, is_l], [source, state, -state], default=0)
        if cold_start:
            waves = np.zeros_like(waves)
        for _ in range(ticks):
            waves, node_v = _tick(network, coefs, waves, sources, fmt)
        state = np.where(is_c | is_l, 2 * waves[:, 0] - 2 * waves[:, 1], 0)
        output[n] = node_v[observe_node] / one_volt
        peak = max(peak, int(np.abs(waves).max()), int(np.abs(state).max()))
    return FixedResult(output, peak, int(np.abs(waves).max()))


def _tick(
    network: WaveNetwork,
    coefs: np.ndarray,
    waves: np.ndarray,
    sources: np.ndarray,
    fmt: FixedFormat,
) -> tuple[np.ndarray, np.ndarray]:
    quarter = shift_right(
        2 * waves[:, 0] - 2 * waves[:, 1] - sources, PART_SHIFT_BITS, fmt.rounding
    )
    to_nets = np.stack([waves[:, 0] - quarter, waves[:, 1] + quarter], axis=1)
    sums = np.zeros(node_count(network.net) + 1, np.int64)
    np.add.at(sums, network.nodes, coefs * (2 * to_nets))
    node_v = shift_right(sums, fmt.coef_bits, fmt.rounding)
    next_waves = np.where(network.is_ground, -to_nets, node_v[network.nodes] - to_nets)
    return next_waves, node_v
