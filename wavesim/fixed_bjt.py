"""Integer NPN transistor for the fixed-point model: Newton steps until the step is zero.

A transistor keeps its two junction voltages from tick to tick. On every tick it takes
Newton steps from there until a step moves the junctions by at most 60 nV (rounding
can keep a step of one unit going back and forth), but at most ``max_steps``. One
step per tick is enough for one transistor driven from outside: the ticks finish the
iteration. A circuit with
positive feedback is not: while an astable multivibrator flips, a transistor that
stops half way feeds the waves energy and they run away. It needs up to 16 steps
on those ticks and 2 or 3 on almost all others.

Everything is an integer:

* voltages in LSB (``2**-frac_bits`` V), currents in ``2**-(frac_bits + CURRENT_EXTRA_BITS)``
  A (2**-36 A, about 15 pA, for 20 fraction bits); the junction
  voltages keep ``guard_bits`` more (one LSB of a junction moves the current by 4e-5),
* ``Is * exp(v / vt)`` as a power of two: the integer part of the exponent is a shift,
  the fraction comes from a table of ``2**f`` with a straight line between entries,
* the base charge of the Gummel-Poon model: ``1 - vbc / VAF`` is one multiply, and the
  knee current (IKF) comes from a table of one variable,
* the Jacobian leaves out the derivatives of the base charge: each of its four entries is
  an exponential times a constant. It only steers the step and does not move the answer,
* one division per tick (the 2 x 2 system), and the step up is damped with a logarithm
  taken from the position of the top bit (Mitchell's approximation),
* the step itself (residuals, Jacobian, determinant) is rounded to ``step_bits``
  significant bits, like a small floating-point number: it only has to point the
  right way. The residuals before rounding are exact.

Every constant is a multiplier with ``CONST_BITS`` significant bits and its own shift.
All of them, and both tables, are computed before synthesis.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .bjt import BjtModel

CURRENT_EXTRA_BITS = 16  # one unit of current x 65536 Ohm = one LSB
CONST_BITS = 24  # significant bits of every constant multiplier
EXPONENT_FRAC_BITS = 20  # fraction bits of the base-2 exponent
EXP_INDEX_BITS = 10  # 1024 steps of 2**f over 0 <= f < 1
EXP_MANTISSA_BITS = 30
JACOBIAN_BITS = 16  # fraction bits of the Jacobian entries
KNEE_FRAC_BITS = 20  # fraction bits of q2 = I / IKF and of the knee factor
KNEE_STEP_BITS = 8  # the knee table has one entry every 2**-8 of q2
KNEE_RANGE = 4  # ... up to q2 = 4 (1025 entries); q2 beyond is clipped
LOG_FRAC_BITS = 16  # fraction bits of the Mitchell logarithm
JUNCTION_GUARD_BITS = 4  # a junction voltage keeps this many bits below the LSB of a wave
STEP_BITS = 18  # significant bits of everything in the Newton step (an 18 x 18 multiplier)
MAX_NEWTON_STEPS = 16  # per tick; the astable multivibrator of docs/02 needs 16 while it flips
SETTLED_V = 2.0**-24  # a step of at most this (1/16 LSB for 20 fraction bits) is settled
JUNCTION_MAX_V = 1.0  # a junction voltage is clipped here (2**39 units of current)


def shift_nearest(value: int, bits: int) -> int:
    """``value / 2**bits`` rounded to nearest; a negative ``bits`` shifts left."""
    if bits <= 0:
        return value << -bits
    return (value + (1 << (bits - 1))) >> bits


@dataclass(frozen=True)
class Constant:
    """A real constant as ``mantissa * 2**-shift``, the mantissa with CONST_BITS bits."""

    mantissa: int
    shift: int

    @classmethod
    def of(cls, value: float) -> Constant:
        if value == 0.0:
            return cls(0, 0)
        shift = CONST_BITS - 1 - math.floor(math.log2(abs(value)))
        return cls(round(value * 2.0**shift), shift)

    def times(self, value: int) -> int:
        return shift_nearest(value * self.mantissa, self.shift)


@dataclass(frozen=True)
class Junctions:
    """What a transistor carries from tick to tick, in LSB."""

    vbe: int = 0
    vbc: int = 0


@dataclass(frozen=True)
class PinCurrents:
    """Current into the base and the collector, in units of the current."""

    base: int
    collector: int


class FixedTransistor:
    """One transistor with the link resistances of its three pins fixed at synthesis."""

    def __init__(
        self,
        model: BjtModel,
        links_ohm: tuple[float, float, float],
        frac_bits: int,
        guard_bits: int = JUNCTION_GUARD_BITS,
        step_bits: int | None = STEP_BITS,
    ) -> None:
        """Junction voltages, the residuals and the drops inside are in units of
        ``2**-(frac_bits + guard_bits)`` V; what goes to the nets is rounded to LSB.
        ``step_bits=None`` keeps every bit of the step."""
        if min(links_ohm) <= 0.0:
            raise ValueError("line resistances must be positive")
        if guard_bits < 0:
            raise ValueError("guard_bits must not be negative")
        self.guard_bits = guard_bits
        self.step_bits = step_bits
        vt, i_s = model.vt, model.saturation_current
        lsb_v = 2.0 ** -(frac_bits + guard_bits)
        unit_a = 2.0 ** -(frac_bits + CURRENT_EXTRA_BITS)
        # exponent of Is * exp(v / vt) in base 2, in units of the current
        self.to_exponent = Constant.of(lsb_v / (vt * math.log(2.0)) * 2.0**EXPONENT_FRAC_BITS)
        self.exponent_offset = round(math.log2(i_s / unit_a) * 2.0**EXPONENT_FRAC_BITS)
        self.saturation = round(i_s / unit_a)
        steps = 1 << EXP_INDEX_BITS
        self.exp_table = tuple(
            round(2.0 ** (k / steps) * 2.0**EXP_MANTISSA_BITS) for k in range(steps + 1)
        )
        self.max_junction = round(JUNCTION_MAX_V / lsb_v)
        self.settled = max(round(SETTLED_V / lsb_v), 1)
        self.inverse_beta_f = Constant.of(1.0 / model.forward_beta)
        self.inverse_beta_r = Constant.of(1.0 / model.reverse_beta)
        self.early = Constant.of(lsb_v / model.forward_early_v * 2.0**KNEE_FRAC_BITS)
        self.knee = Constant.of(unit_a / model.forward_knee_current * 2.0**KNEE_FRAC_BITS)
        q2 = [k / (1 << KNEE_STEP_BITS) for k in range((KNEE_RANGE << KNEE_STEP_BITS) + 1)]
        self.knee_table = tuple(
            round(2.0 / (1.0 + math.sqrt(1.0 + 4.0 * x)) * 2**KNEE_FRAC_BITS) for x in q2
        )
        z_b, z_c, z_e = links_ohm
        to_lsb = unit_a / lsb_v  # ohm x current unit -> LSB
        self.z_base, self.z_collector, self.z_emitter = (Constant.of(z * to_lsb) for z in links_ohm)
        b_f, b_r = model.forward_beta, model.reverse_beta
        jac = unit_a / vt * 2.0**JACOBIAN_BITS  # ohm x current unit -> Jacobian units
        self.j11 = Constant.of(((z_b + z_e) / b_f + z_e) * jac)
        self.j12 = Constant.of(((z_b + z_e) / b_r - z_e * (1.0 + 1.0 / b_r)) * jac)
        self.j21 = Constant.of((z_b / b_f - z_c) * jac)
        self.j22 = Constant.of((z_b / b_r + z_c * (1.0 + 1.0 / b_r)) * jac)
        vt_lsb = vt / lsb_v
        self.two_vt = round(2.0 * vt_lsb)
        self.vt_lsb = round(vt_lsb)
        self.log2_vt = round(math.log2(vt_lsb) * 2.0**LOG_FRAC_BITS)
        self.log_to_lsb = Constant.of(vt_lsb * math.log(2.0) * 2.0**-LOG_FRAC_BITS)
        self.peaks: dict[str, int] = {}
        self.step_counts: dict[int, int] = {}  # steps taken on a tick -> how many ticks

    def exponential(self, v: int) -> int:
        """``Is * exp(v / vt)`` in units of the current."""
        y = self.to_exponent.times(v) + self.exponent_offset
        whole, fraction = y >> EXPONENT_FRAC_BITS, y & ((1 << EXPONENT_FRAC_BITS) - 1)
        part_bits = EXPONENT_FRAC_BITS - EXP_INDEX_BITS
        index, part = fraction >> part_bits, fraction & ((1 << part_bits) - 1)
        low, high = self.exp_table[index], self.exp_table[index + 1]
        mantissa = low + shift_nearest((high - low) * part, part_bits)
        return shift_nearest(mantissa, EXP_MANTISSA_BITS - whole)

    def _knee_factor(self, forward: int) -> int:
        """``2 / (1 + sqrt(1 + 4 I / IKF))`` with KNEE_FRAC_BITS fraction bits."""
        q2 = min(max(self.knee.times(forward), 0), KNEE_RANGE << KNEE_FRAC_BITS)
        part_bits = KNEE_FRAC_BITS - KNEE_STEP_BITS
        index, part = q2 >> part_bits, q2 & ((1 << part_bits) - 1)
        low = self.knee_table[index]
        high = self.knee_table[min(index + 1, len(self.knee_table) - 1)]
        return low + shift_nearest((high - low) * part, part_bits)

    def currents(self, junctions: Junctions) -> tuple[PinCurrents, int, int]:
        """Pin currents and the two exponentials (for the Jacobian)."""
        e_be, e_bc = self.exponential(junctions.vbe), self.exponential(junctions.vbc)
        forward, reverse = e_be - self.saturation, e_bc - self.saturation
        one = 1 << KNEE_FRAC_BITS
        early = one - self.early.times(junctions.vbc)
        transport = shift_nearest(
            shift_nearest((forward - reverse) * early, KNEE_FRAC_BITS) * self._knee_factor(forward),
            KNEE_FRAC_BITS,
        )
        to_base = self.inverse_beta_r.times(reverse)
        base = self.inverse_beta_f.times(forward) + to_base
        self._note("current", max(abs(base), abs(transport)))
        return PinCurrents(base, transport - to_base), e_be, e_bc

    def pin_drops(self, cur: PinCurrents) -> tuple[int, int, int]:
        """Link resistance x current into the pin, in LSB of a wave."""
        return tuple(shift_nearest(d, self.guard_bits) for d in self.drops(cur))  # type: ignore[return-value]

    def drops(self, cur: PinCurrents) -> tuple[int, int, int]:
        """Link resistance x current into the pin (base, collector, emitter), with the
        guard bits."""
        return (
            self.z_base.times(cur.base),
            self.z_collector.times(cur.collector),
            -self.z_emitter.times(cur.base + cur.collector),
        )

    def solve(self, seen: tuple[int, int, int], junctions: Junctions, max_steps: int) -> Junctions:
        """Newton steps until one moves the junctions by at most SETTLED_V, at most
        ``max_steps``. The last step is kept even when it is that small."""
        settled = self.settled
        taken = 0
        while taken < max_steps:
            moved = self.step(seen, junctions)
            taken += 1
            change = max(abs(moved.vbe - junctions.vbe), abs(moved.vbc - junctions.vbc))
            junctions = moved
            if change <= settled:
                break
        self.step_counts[taken] = self.step_counts.get(taken, 0) + 1
        return junctions

    def step(self, seen: tuple[int, int, int], junctions: Junctions) -> Junctions:
        """One Newton step toward the junctions that meet the lines (``seen`` = 2 x wave,
        in LSB)."""
        s_b, s_c, s_e = (v << self.guard_bits for v in seen)
        cur, e_be, e_bc = self.currents(junctions)
        d_b, d_c, d_e = self.drops(cur)
        f1 = junctions.vbe - (s_b - s_e) + d_b - d_e
        f2 = junctions.vbc - (s_b - s_c) + d_b - d_c
        self._note("residual", max(abs(f1), abs(f2)))
        one = 1 << JACOBIAN_BITS
        f1, f2, j11, j12, j21, j22 = (
            self._round(x)
            for x in (
                f1,
                f2,
                one + self.j11.times(e_be),
                self.j12.times(e_bc),
                self.j21.times(e_be),
                one + self.j22.times(e_bc),
            )
        )
        self._note("jacobian", max(abs(j11), abs(j12), abs(j21), abs(j22)))
        det = self._round(j11 * j22 - j12 * j21)
        num_be = self._round(f1 * j22 - f2 * j12)
        num_bc = self._round(j11 * f2 - j21 * f1)
        self._note("det", det)
        self._note("numerator", max(abs(num_be), abs(num_bc)))
        vbe = self._limit(junctions.vbe - _divide(num_be << JACOBIAN_BITS, det), junctions.vbe)
        vbc = self._limit(junctions.vbc - _divide(num_bc << JACOBIAN_BITS, det), junctions.vbc)
        return Junctions(vbe, vbc)

    def _limit(self, new: int, old: int) -> int:
        """Damp a large step up as ``limit_junction`` does, with a Mitchell logarithm."""
        if new > old and new - old >= self.two_vt:
            excess = new - old - self.vt_lsb  # (step / vt - 1) x vt
            top = excess.bit_length() - 1
            log2 = (top << LOG_FRAC_BITS) + (((excess - (1 << top)) << LOG_FRAC_BITS) >> top)
            new = old + self.two_vt + self.log_to_lsb.times(log2 - self.log2_vt)
        return min(new, self.max_junction)

    def _round(self, value: int) -> int:
        """``value`` with only its top ``step_bits`` significant bits (rounded)."""
        if self.step_bits is None:
            return value
        drop = abs(value).bit_length() - self.step_bits
        if drop <= 0:
            return value
        magnitude = shift_nearest(abs(value), drop) << drop
        return magnitude if value >= 0 else -magnitude

    def _note(self, name: str, value: int) -> None:
        self.peaks[name] = max(self.peaks.get(name, 0), abs(value).bit_length())


def _divide(numerator: int, denominator: int) -> int:
    """Rounded to nearest; the denominator is positive wherever the step is taken."""
    if denominator <= 0:
        raise ValueError("the Jacobian of a transistor is not positive definite")
    return (2 * numerator + denominator) // (2 * denominator)
