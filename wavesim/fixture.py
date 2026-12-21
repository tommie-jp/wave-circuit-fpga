"""Virtual VNA fixture: a DUT between a source and a load of the same resistance Z0.

Series arrangement                       Shunt arrangement

Vs - Z0 - n1 - [DUT] - n2 -+             Vs - Z0 - n1 --------+
                           Z0                      |          Z0
                           |                     [DUT]        |
                          GND                     GND        GND
output: n2                               output: n1

The DUT is one R, C, L or diode, or several of them joined in series and in parallel.
The formulas are those of the analog circuit. A simulator that uses the trapezoidal
rule answers at frequency f what the analog circuit answers at ``warped_hz(f)``.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, NamedTuple

import numpy as np

from .float_sim import InputSignal
from .measure import sine_phasor
from .netlist import DEFAULT_SAMPLE_RATE_HZ, Netlist, Part
from .signals import sine

LinearKind = Literal["R", "C", "L"]
DutKind = Literal["R", "C", "L", "D"]
Arrangement = Literal["through", "open", "series", "shunt"]

DEFAULT_Z0_OHM = 50.0
DEFAULT_SETTLE_SAMPLES = 480  # 10 ms at 48 kHz
_MIN_MEASURE_SAMPLES = 48
_INPUT_NODE = 1
_SERIES_OUTPUT_NODE = 2


@dataclass(frozen=True)
class Leaf:
    """One resistor, capacitor, inductor or diode.

    A diode has no value. Its anode is on the side of the source (series arrangement)
    or on the signal line (shunt arrangement); ``reverse`` turns it around.
    """

    kind: DutKind
    value: float = 0.0
    reverse: bool = False


@dataclass(frozen=True)
class Series:
    items: tuple[Dut, ...]


@dataclass(frozen=True)
class Parallel:
    items: tuple[Dut, ...]


Dut = Leaf | Series | Parallel


def part(kind: LinearKind, value: float) -> Leaf:
    return Leaf(kind, value)


def diode(reverse: bool = False) -> Leaf:
    return Leaf("D", reverse=reverse)


def in_series(*items: Dut) -> Series:
    if len(items) < 2:
        raise ValueError("in_series needs two items or more")
    return Series(items)


def in_parallel(*items: Dut) -> Parallel:
    if len(items) < 2:
        raise ValueError("in_parallel needs two items or more")
    return Parallel(items)


class SParameters(NamedTuple):
    s21: complex  # transmission: 2 x output voltage / source voltage
    s11: complex  # reflection at the input: 2 x input voltage / source voltage - 1


@dataclass(frozen=True)
class Fixture:
    """A netlist with one source, and the two nodes a VNA would read."""

    net: Netlist
    z0: float
    arrangement: Arrangement
    dut: Dut | None
    output_node: int
    input_node: int = _INPUT_NODE

    def formula(self, freq_hz: float) -> SParameters:
        """S21 and S11 of the analog circuit at ``freq_hz`` (above 0). Linear DUTs only."""
        if self.dut is None:
            return SParameters(1.0, 0.0) if self.arrangement == "through" else SParameters(0.0, 1.0)
        z = impedance(self.dut, freq_hz)
        if self.arrangement == "series":
            return SParameters(series_s21(z, self.z0), series_s11(z, self.z0))
        return SParameters(shunt_s21(z, self.z0), shunt_s11(z, self.z0))


def _source(z0: float) -> Part:
    if not z0 > 0.0:
        raise ValueError("z0 must be positive")
    return Part("Vs", "V", _INPUT_NODE, 0, z0)


_Placed = tuple[DutKind, int, int, float]  # kind, pos, neg, value


def _place(dut: Dut, pos: int, neg: int, free_node: int) -> tuple[tuple[_Placed, ...], int]:
    """The parts of ``dut`` between two nodes, and the next unused node number."""
    if isinstance(dut, Leaf):
        if dut.reverse:
            pos, neg = neg, pos
        return ((dut.kind, pos, neg, dut.value),), free_node
    placed: tuple[_Placed, ...] = ()
    if isinstance(dut, Parallel):
        for item in dut.items:
            more, free_node = _place(item, pos, neg, free_node)
            placed += more
        return placed, free_node
    start = pos
    for index, item in enumerate(dut.items):
        last = index == len(dut.items) - 1
        end = neg if last else free_node
        more, free_node = _place(item, start, end, free_node if last else free_node + 1)
        placed += more
        start = end
    return placed, free_node


def _dut_parts(dut: Dut, pos: int, neg: int, free_node: int) -> tuple[Part, ...]:
    placed, _ = _place(dut, pos, neg, free_node)
    return tuple(Part(f"X{k + 1}", *one) for k, one in enumerate(placed))


def through_fixture(z0: float = DEFAULT_Z0_OHM) -> Fixture:
    """Source and load on one node: S21 = 1."""
    net = (_source(z0), Part("RL", "R", _INPUT_NODE, 0, z0))
    return Fixture(net, z0, "through", None, _INPUT_NODE)


def open_fixture(z0: float = DEFAULT_Z0_OHM) -> Fixture:
    """Source and load on two nodes with nothing between them: S21 = 0."""
    net = (_source(z0), Part("RL", "R", _SERIES_OUTPUT_NODE, 0, z0))
    return Fixture(net, z0, "open", None, _SERIES_OUTPUT_NODE)


def series_fixture(dut: Dut, z0: float = DEFAULT_Z0_OHM) -> Fixture:
    """The DUT between the source and the load."""
    net = (
        _source(z0),
        *_dut_parts(dut, _INPUT_NODE, _SERIES_OUTPUT_NODE, _SERIES_OUTPUT_NODE + 1),
        Part("RL", "R", _SERIES_OUTPUT_NODE, 0, z0),
    )
    return Fixture(net, z0, "series", dut, _SERIES_OUTPUT_NODE)


def shunt_fixture(dut: Dut, z0: float = DEFAULT_Z0_OHM) -> Fixture:
    """The DUT from the signal line to ground."""
    net = (
        _source(z0),
        *_dut_parts(dut, _INPUT_NODE, 0, _INPUT_NODE + 1),
        Part("RL", "R", _INPUT_NODE, 0, z0),
    )
    return Fixture(net, z0, "shunt", dut, _INPUT_NODE)


def impedance(dut: Dut, freq_hz: float) -> complex:
    """Impedance of ideal R, C and L at a frequency above 0."""
    if not freq_hz > 0.0:
        raise ValueError("freq_hz must be positive")
    if isinstance(dut, Series):
        return sum(impedance(item, freq_hz) for item in dut.items)
    if isinstance(dut, Parallel):
        return 1.0 / sum(1.0 / impedance(item, freq_hz) for item in dut.items)
    omega = 2.0 * math.pi * freq_hz
    if dut.kind == "R":
        return complex(dut.value)
    if dut.kind == "C":
        return 1.0 / (1j * omega * dut.value)
    if dut.kind == "L":
        return 1j * omega * dut.value
    raise ValueError(f"no impedance for part kind: {dut.kind!r}")


def warped_hz(freq_hz: float, sample_rate_hz: float) -> float:
    """Analog frequency that the trapezoidal rule at ``sample_rate_hz`` maps ``freq_hz`` to."""
    if not 0.0 < freq_hz < sample_rate_hz / 2.0:
        raise ValueError("freq_hz must be between 0 and half the sample rate")
    return sample_rate_hz / math.pi * math.tan(math.pi * freq_hz / sample_rate_hz)


def series_s21(z: complex, z0: float) -> complex:
    return 2.0 * z0 / (2.0 * z0 + z)


def series_s11(z: complex, z0: float) -> complex:
    return z / (z + 2.0 * z0)


def shunt_s21(z: complex, z0: float) -> complex:
    return 2.0 * z / (2.0 * z + z0)


def shunt_s11(z: complex, z0: float) -> complex:
    return -z0 / (2.0 * z + z0)


# run(net, input signal, sample count, node to observe) -> the voltage of that node
Runner = Callable[[Netlist, InputSignal, int, int], np.ndarray]


def settled_phasors(
    net: Netlist,
    nodes: tuple[int, ...],
    run: Runner,
    freq_hz: float,
    volts: float,
    sample_rate_hz: float = DEFAULT_SAMPLE_RATE_HZ,
    settle_samples: int = DEFAULT_SETTLE_SAMPLES,
) -> tuple[complex, ...]:
    """Each node's voltage as a fraction of the source, read from a settled sine response.

    The sine starts from 0, runs for ``settle_samples`` (rounded up to whole periods),
    and is then read over whole periods. One period must be a whole number of samples.
    """
    period = round(sample_rate_hz / freq_hz)
    if period < 3 or abs(period * freq_hz - sample_rate_hz) > 1e-6 * sample_rate_hz:
        raise ValueError("one period must be a whole number of samples (3 or more)")
    settle = math.ceil(settle_samples / period) * period
    measure = math.ceil(_MIN_MEASURE_SAMPLES / period) * period
    count = settle + measure
    signal = sine(freq_hz, volts, sample_rate_hz)
    source = sine_phasor(
        np.array([signal(n) for n in range(settle, count)]), freq_hz, sample_rate_hz
    )
    return tuple(
        sine_phasor(run(net, signal, count, node)[settle:], freq_hz, sample_rate_hz) / source
        for node in nodes
    )


def measure_s_parameters(
    fixture: Fixture,
    run: Runner,
    freq_hz: float,
    volts: float,
    sample_rate_hz: float = DEFAULT_SAMPLE_RATE_HZ,
    settle_samples: int = DEFAULT_SETTLE_SAMPLES,
) -> SParameters:
    """S21 and S11 the way a VNA reads them, from the settled sine response of ``run``."""
    output, input_ = settled_phasors(
        fixture.net,
        (fixture.output_node, fixture.input_node),
        run,
        freq_hz,
        volts,
        sample_rate_hz,
        settle_samples,
    )
    return SParameters(2.0 * output, 2.0 * input_ - 1.0)
