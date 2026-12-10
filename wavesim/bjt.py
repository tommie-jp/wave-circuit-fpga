"""NPN transistor (SPICE Gummel-Poon, DC part), solved against the lines on its three pins.

The equations are those of the SPICE Gummel-Poon model with the Early voltage
(VAF) and the forward knee current (IKF), and every other optional parameter
left at its default (no reverse Early effect, no leakage terms, no capacitance,
no series resistance): LTspice ``NPN(Is=... BF=... BR=... VAF=... IKF=...)``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .diode import BOLTZMANN_OVER_CHARGE, KELVIN_OFFSET

_NEWTON_MAX_ITERATIONS = 200
_NEWTON_TOLERANCE_V = 1e-12  # rounding alone leaves about 1e-13 in a saturated transistor
_EXP_LIMIT = 80.0  # exp() argument above which the curve is continued as a straight line


@dataclass(frozen=True)
class BjtCurrents:
    """Base and collector current (into the pins) and their partial derivatives."""

    base: float
    collector: float
    d_base_d_vbe: float
    d_base_d_vbc: float
    d_collector_d_vbe: float
    d_collector_d_vbc: float


@dataclass(frozen=True)
class BjtModel:
    saturation_current: float = 1e-14
    forward_beta: float = 100.0
    reverse_beta: float = 1.0
    forward_early_v: float = math.inf  # VAF
    forward_knee_current: float = math.inf  # IKF
    temperature_c: float = 27.0

    @property
    def vt(self) -> float:
        return BOLTZMANN_OVER_CHARGE * (self.temperature_c + KELVIN_OFFSET)

    def currents(self, vbe: float, vbc: float) -> BjtCurrents:
        """Currents flowing into the base and the collector at the given junction voltages."""
        i_s, vt = self.saturation_current, self.vt
        e_be, d_be = _exp_and_slope(vbe / vt)
        e_bc, d_bc = _exp_and_slope(vbc / vt)
        g_be, g_bc = i_s * d_be / vt, i_s * d_bc / vt
        forward = i_s * (e_be - 1.0)
        reverse = i_s * (e_bc - 1.0)
        # base charge qb = q1 (1 + sqrt(1 + 4 q2)) / 2
        q1 = 1.0 / (1.0 - vbc / self.forward_early_v)
        q2 = forward / self.forward_knee_current
        root = math.sqrt(1.0 + 4.0 * q2)
        half_sum = (1.0 + root) / 2.0
        qb = q1 * half_sum
        d_qb_d_vbe = q1 * (g_be / self.forward_knee_current) / root
        d_qb_d_vbc = q1 * q1 / self.forward_early_v * half_sum
        transport = forward - reverse
        transport_slope = transport / (qb * qb)
        return BjtCurrents(
            base=forward / self.forward_beta + reverse / self.reverse_beta,
            collector=transport / qb - reverse / self.reverse_beta,
            d_base_d_vbe=g_be / self.forward_beta,
            d_base_d_vbc=g_bc / self.reverse_beta,
            d_collector_d_vbe=g_be / qb - transport_slope * d_qb_d_vbe,
            d_collector_d_vbc=-g_bc / qb - transport_slope * d_qb_d_vbc - g_bc / self.reverse_beta,
        )

    def solve_on_lines(
        self,
        seen: tuple[float, float, float],
        resistance: tuple[float, float, float],
        guess: tuple[float, float],
    ) -> tuple[float, float, BjtCurrents]:
        """Junction voltages where the transistor meets the lines on its pins.

        ``seen`` and ``resistance`` describe each pin (base, collector, emitter) as
        a Thevenin source: the pin voltage is ``seen - resistance * current_into_pin``.
        Returns (vbe, vbc, currents). Only this transistor's own pins are involved.
        """
        (s_b, s_c, s_e), (z_b, z_c, z_e) = seen, resistance
        if min(resistance) <= 0.0:
            raise ValueError("line resistances must be positive")
        vbe, vbc = guess
        for _ in range(_NEWTON_MAX_ITERATIONS):
            cur = self.currents(vbe, vbc)
            ib, ic = cur.base, cur.collector
            # vbe = s_b - z_b ib - (s_e + z_e (ib + ic)), vbc = s_b - z_b ib - (s_c - z_c ic)
            f1 = vbe - (s_b - s_e - z_b * ib - z_e * (ib + ic))
            f2 = vbc - (s_b - s_c - z_b * ib + z_c * ic)
            j11 = 1.0 + (z_b + z_e) * cur.d_base_d_vbe + z_e * cur.d_collector_d_vbe
            j12 = (z_b + z_e) * cur.d_base_d_vbc + z_e * cur.d_collector_d_vbc
            j21 = z_b * cur.d_base_d_vbe - z_c * cur.d_collector_d_vbe
            j22 = 1.0 + z_b * cur.d_base_d_vbc - z_c * cur.d_collector_d_vbc
            det = j11 * j22 - j12 * j21
            step_be = (f1 * j22 - f2 * j12) / det
            step_bc = (j11 * f2 - j21 * f1) / det
            new_be = limit_junction(vbe - step_be, vbe, self.vt)
            new_bc = limit_junction(vbc - step_bc, vbc, self.vt)
            change = max(abs(new_be - vbe), abs(new_bc - vbc))
            vbe, vbc = new_be, new_bc
            if change < _NEWTON_TOLERANCE_V:
                return vbe, vbc, self.currents(vbe, vbc)
        raise RuntimeError("transistor did not converge on its lines")


def limit_junction(new_v: float, old_v: float, vt: float) -> float:
    """Damp large upward steps of a junction voltage so that exp() cannot run away."""
    if new_v <= old_v or new_v - old_v < 2.0 * vt:
        return new_v
    return old_v + vt * (2.0 + math.log1p((new_v - old_v) / vt - 2.0))


def _exp_and_slope(x: float) -> tuple[float, float]:
    """exp(x) and its slope, continued as a straight line above _EXP_LIMIT."""
    if x <= _EXP_LIMIT:
        value = math.exp(x)
        return value, value
    edge = math.exp(_EXP_LIMIT)
    return edge * (1.0 + x - _EXP_LIMIT), edge


# 2SC1815-GR, DC part of the widely shared community card (Is, BF, BR, VAF, IKF).
# The card's capacitances (CJE, CJC), transit times (TF, TR) and RC = 1 ohm are left out.
SC1815_GR = BjtModel(
    saturation_current=2.04e-15,
    forward_beta=300.0,
    reverse_beta=3.377,
    forward_early_v=100.0,
    forward_knee_current=0.2,
)
