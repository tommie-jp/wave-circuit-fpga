"""Ideal Shockley diode, solved against the line a part sees on its pins."""

from __future__ import annotations

import math
from dataclasses import dataclass

BOLTZMANN_OVER_CHARGE = 8.617333262e-5  # V/K
KELVIN_OFFSET = 273.15
_OMEGA_MAX_ITERATIONS = 50
_OMEGA_RELATIVE_TOLERANCE = 1e-15
_OMEGA_TINY_BELOW = -40.0  # w = exp(z) to the last bit below this


@dataclass(frozen=True)
class DiodeModel:
    """i = saturation_current * (exp(v / n_vt) - 1). No series resistance, no capacitance."""

    saturation_current: float = 1e-9
    emission: float = 1.8
    temperature_c: float = 27.0

    @property
    def n_vt(self) -> float:
        return self.emission * BOLTZMANN_OVER_CHARGE * (self.temperature_c + KELVIN_OFFSET)

    def current(self, voltage: float) -> float:
        return self.saturation_current * math.expm1(voltage / self.n_vt)

    def current_on_line(self, source_voltage: float, source_resistance: float) -> float:
        """Current where the diode curve crosses ``v = source_voltage - source_resistance * i``.

        Closed form through the Wright omega function, so the part needs no
        knowledge of anything beyond its own pins.
        """
        if source_resistance <= 0.0:
            raise ValueError("source_resistance must be positive")
        k = source_resistance * self.saturation_current / self.n_vt
        y = (source_voltage + source_resistance * self.saturation_current) / self.n_vt
        x = y - wright_omega(y + math.log(k))  # x = v / n_vt
        return (source_voltage - x * self.n_vt) / source_resistance


def wright_omega(z: float) -> float:
    """Solve w + ln(w) = z for w > 0 by Newton iteration."""
    if z < _OMEGA_TINY_BELOW:  # far in reverse: exp(z) may underflow to 0, which has no log
        return math.exp(z)
    w = z if z > 1.0 else math.exp(z)
    for _ in range(_OMEGA_MAX_ITERATIONS):
        w_next = w * (1.0 + z - math.log(w)) / (1.0 + w)
        if abs(w_next - w) <= _OMEGA_RELATIVE_TOLERANCE * abs(w_next):
            return w_next
        w = w_next
    return w
