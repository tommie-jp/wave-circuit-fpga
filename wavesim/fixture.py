"""Virtual VNA fixture: a part between a source and a load of the same resistance Z0.

Series arrangement                       Shunt arrangement

Vs - Z0 - n1 - [DUT] - n2 -+             Vs - Z0 - n1 --------+
                           Z0                      |          Z0
                           |                     [DUT]        |
                          GND                     GND        GND
output: n2                               output: n1

The formulas are those of the analog circuit. A simulator that uses the trapezoidal
rule answers at frequency f what the analog circuit answers at ``warped_hz(f)``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from .netlist import Netlist, Part

LinearKind = Literal["R", "C", "L"]

DEFAULT_Z0_OHM = 50.0
_INPUT_NODE = 1
_SERIES_OUTPUT_NODE = 2


@dataclass(frozen=True)
class Fixture:
    """A netlist with one source, and the two nodes a VNA would read."""

    net: Netlist
    z0: float
    output_node: int
    input_node: int = _INPUT_NODE

    def s21(self, output: complex, source: complex) -> complex:
        """Transmission, from the phasors of the output node and of the source voltage."""
        return 2.0 * output / source

    def s11(self, input_: complex, source: complex) -> complex:
        """Reflection at the input, from the phasors of the input node and of the source."""
        return 2.0 * input_ / source - 1.0


def _source(z0: float) -> Part:
    if not z0 > 0.0:
        raise ValueError("z0 must be positive")
    return Part("Vs", "V", _INPUT_NODE, 0, z0)


def through_fixture(z0: float = DEFAULT_Z0_OHM) -> Fixture:
    """Source and load on one node: S21 = 1."""
    return Fixture((_source(z0), Part("RL", "R", _INPUT_NODE, 0, z0)), z0, _INPUT_NODE)


def open_fixture(z0: float = DEFAULT_Z0_OHM) -> Fixture:
    """Source and load on two nodes with nothing between them: S21 = 0."""
    net = (_source(z0), Part("RL", "R", _SERIES_OUTPUT_NODE, 0, z0))
    return Fixture(net, z0, _SERIES_OUTPUT_NODE)


def series_fixture(kind: LinearKind, value: float, z0: float = DEFAULT_Z0_OHM) -> Fixture:
    """The part between the source and the load."""
    net = (
        _source(z0),
        Part("X1", kind, _INPUT_NODE, _SERIES_OUTPUT_NODE, value),
        Part("RL", "R", _SERIES_OUTPUT_NODE, 0, z0),
    )
    return Fixture(net, z0, _SERIES_OUTPUT_NODE)


def shunt_fixture(kind: LinearKind, value: float, z0: float = DEFAULT_Z0_OHM) -> Fixture:
    """The part from the signal line to ground."""
    net = (
        _source(z0),
        Part("X1", kind, _INPUT_NODE, 0, value),
        Part("RL", "R", _INPUT_NODE, 0, z0),
    )
    return Fixture(net, z0, _INPUT_NODE)


def impedance(kind: LinearKind, value: float, freq_hz: float) -> complex:
    """Impedance of an ideal resistor, capacitor or inductor at a frequency above 0."""
    if not freq_hz > 0.0:
        raise ValueError("freq_hz must be positive")
    omega = 2.0 * math.pi * freq_hz
    if kind == "R":
        return complex(value)
    if kind == "C":
        return 1.0 / (1j * omega * value)
    if kind == "L":
        return 1j * omega * value
    raise ValueError(f"no impedance for part kind: {kind!r}")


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
