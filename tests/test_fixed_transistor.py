"""The integer transistor (wavesim/fixed_bjt.py) and the integer model with transistors.

The numbers are those of experiments/fixed_transistor.py and docs/13, stage 6.
"""

import math

import numpy as np
import pytest

from wavesim.bjt import SC1815_GR
from wavesim.fixed_bjt import (
    CURRENT_EXTRA_BITS,
    JUNCTION_GUARD_BITS,
    Constant,
    FixedTransistor,
    Junctions,
)
from wavesim.fixed_sim import FixedFormat, simulate_fixed
from wavesim.float_sim import simulate
from wavesim.links import part_links
from wavesim.measure import oscillation_hz, switching_inputs
from wavesim.netlist import (
    ASTABLE,
    CE_AMPLIFIER,
    COMMON_EMITTER,
    DEFAULT_SAMPLE_RATE_HZ,
    EMITTER_FOLLOWER,
    SCHMITT,
)
from wavesim.reference import simulate_mna
from wavesim.signals import amplifier_inputs, schmitt_inputs, supply_only, transistor_inputs

RATE = DEFAULT_SAMPLE_RATE_HZ
LSB_V = 2.0**-20
JUNCTION_V = 2.0 ** -(20 + JUNCTION_GUARD_BITS)
CURRENT_A = 2.0 ** -(20 + CURRENT_EXTRA_BITS)
LINKS = (10e3, 4.7e3, 133.3)  # the common emitter's base, collector and emitter
SAMPLES = 241
DIFFERENCE = FixedFormat(net_form="difference")
MATCHED = {"match_transistor_links": True}
EMITTER_100 = {**MATCHED, "grounded_emitter_ohm": 100.0}


def _transistor() -> FixedTransistor:
    return FixedTransistor(SC1815_GR, LINKS, 20)


def _junction(volts: float) -> int:
    return round(volts / JUNCTION_V)


# --- The transistor by itself --------------------------------------------------------


def test_a_constant_keeps_24_significant_bits():
    constant = Constant.of(1.0 / 300.0)

    assert 1 << 23 <= constant.mantissa < 1 << 24
    assert constant.times(300 << 20) == pytest.approx(1 << 20, abs=1)


def test_exponential_is_a_power_of_two_from_a_table():
    """1.7e-6 from 0.6 V to 0.85 V: the junction's own step is 0.06 uV, or 2.3e-6."""
    transistor = _transistor()
    for millivolts in range(600, 851, 5):
        volts = millivolts / 1000.0
        exact = SC1815_GR.saturation_current * math.exp(volts / SC1815_GR.vt)

        assert transistor.exponential(_junction(volts)) * CURRENT_A == pytest.approx(
            exact, rel=3e-6
        )


@pytest.mark.parametrize("vbe", [0.6, 0.65, 0.7, 0.75])
@pytest.mark.parametrize("vbc", [-8.0, -1.0, 0.0, 0.5, 0.65])
def test_currents_follow_the_gummel_poon_model(vbe, vbc):
    """Early voltage and knee current included (one multiply and a small table)."""
    exact = SC1815_GR.currents(vbe, vbc)

    got, _, _ = _transistor().currents(Junctions(_junction(vbe), _junction(vbc)))

    assert got.collector * CURRENT_A == pytest.approx(exact.collector, rel=5e-5)
    assert got.base * CURRENT_A == pytest.approx(exact.base, abs=1e-10)


@pytest.mark.parametrize(
    ("seen", "vbc_uv"),
    [
        ((2.0, 9.0, 0.0), 0.1),
        ((1.0, 9.0, 0.0), 12.0),
        ((0.8, 9.0, 0.0), 12.0),
        ((3.0, 2.0, 0.0), 0.1),
    ],
    ids=["saturated", "edge", "active", "reverse-free"],
)
def test_newton_steps_end_where_the_float_solver_ends(seen, vbc_uv):
    """vbe within 0.1 uV. In the active region the collector's 4.7 kOhm times the
    transfer conductance (about 235) turns that into up to 10 uV of vbc."""
    vbe, vbc, _ = SC1815_GR.solve_on_lines(seen, LINKS, (0.0, 0.0))

    junctions = _transistor().solve(
        tuple(round(v / LSB_V) for v in seen), Junctions(), max_steps=100
    )

    assert junctions.vbe * JUNCTION_V == pytest.approx(vbe, abs=1e-7)
    assert junctions.vbc * JUNCTION_V == pytest.approx(vbc, abs=vbc_uv * 1e-6)


def test_rejects_bad_links_and_guard_bits():
    with pytest.raises(ValueError, match="positive"):
        FixedTransistor(SC1815_GR, (10e3, 0.0, 100.0), 20)
    with pytest.raises(ValueError, match="guard_bits"):
        FixedTransistor(SC1815_GR, LINKS, 20, guard_bits=-1)


def test_rejects_zero_newton_steps():
    with pytest.raises(ValueError, match="newton_steps"):
        simulate_fixed(COMMON_EMITTER, transistor_inputs, 2, 1, 3, newton_steps=0)


# --- One transistor in the integer model ---------------------------------------------


def _distance_mv(net, ticks: int, options: dict, **fixed_options) -> float:
    reference = simulate_mna(net, transistor_inputs, SAMPLES, 3)
    fixed = simulate_fixed(
        net, transistor_inputs, SAMPLES, ticks, 3, DIFFERENCE, **options, **fixed_options
    )
    return 1e3 * float(np.abs(fixed.output - reference).max())


def test_follower_with_matched_links_comes_within_3_uv():
    """The float model comes to 0.4 uV at 64 ticks; the integer model stops at 3 uV."""
    assert _distance_mv(EMITTER_FOLLOWER, 32, MATCHED) < 0.005
    assert _distance_mv(EMITTER_FOLLOWER, 64, MATCHED) < 0.005


def test_common_emitter_needs_more_than_one_newton_step_at_16_ticks():
    """One step per tick: 26 mV off at 16 ticks. Up to 16 steps: 0.4 mV, as the float model."""
    assert _distance_mv(COMMON_EMITTER, 16, EMITTER_100, newton_steps=1) > 20.0
    assert _distance_mv(COMMON_EMITTER, 16, EMITTER_100) < 0.6
    assert _distance_mv(COMMON_EMITTER, 32, EMITTER_100) < 0.4


def test_common_emitter_error_is_a_few_lsb_at_the_input():
    """170 LSB at the collector is the stage's gain (up to 88) times a few LSB at the base."""
    reference = simulate_mna(COMMON_EMITTER, transistor_inputs, SAMPLES, 3)

    def nudged(n: int) -> tuple[float, float]:
        signal, supply = transistor_inputs(n)
        return signal + 1e-6, supply

    gain = (simulate_mna(COMMON_EMITTER, nudged, SAMPLES, 3) - reference) / 1e-6
    links = part_links(COMMON_EMITTER, RATE, 0.5)
    wave = simulate(
        COMMON_EMITTER, transistor_inputs, SAMPLES, 128, 3, link_ohm=links, **EMITTER_100
    )
    fixed = simulate_fixed(
        COMMON_EMITTER, transistor_inputs, SAMPLES, 128, 3, DIFFERENCE, **EMITTER_100
    )
    error = (fixed.output - wave) / LSB_V
    steep = np.abs(gain) > 1.0

    assert np.abs(error).max() > 100.0
    assert np.abs(error[steep] / gain[steep]).max() < 8.0
    assert fixed.transistor_bits["current"] <= 28


# --- Circuits with feedback ----------------------------------------------------------


def test_astable_flips_only_with_several_newton_steps_per_tick():
    """141.18 Hz as the float model at 128 ticks (LTspice: 141.1 Hz). With one step
    per tick the waves run away while it flips and it never oscillates."""
    samples = 1200
    links = part_links(ASTABLE, RATE, 0.5)
    wave = simulate(ASTABLE, supply_only, samples, 128, 2, link_ohm=links, **MATCHED)
    several = simulate_fixed(ASTABLE, supply_only, samples, 128, 2, DIFFERENCE, **MATCHED)
    one = simulate_fixed(
        ASTABLE, supply_only, samples, 128, 2, DIFFERENCE, newton_steps=1, **MATCHED
    )

    late = slice(samples // 2, None)
    assert oscillation_hz(several.output[late], RATE) == pytest.approx(
        oscillation_hz(wave[late], RATE), abs=0.01
    )
    assert one.output[late].min() > 8.0  # Q1 stays off
    capped = several.newton_steps[16] / sum(several.newton_steps.values())
    assert capped < 0.001


def test_schmitt_trigger_switches_where_the_float_model_does():
    samples = 2400
    vin = np.array([schmitt_inputs(n)[0] for n in range(samples)])
    fixed = simulate_fixed(SCHMITT, schmitt_inputs, samples, 32, 7, DIFFERENCE, **MATCHED)

    switched = switching_inputs(vin, fixed.output, 6.0)

    assert (max(switched), min(switched)) == pytest.approx((3.858, 2.046), abs=1e-3)


@pytest.mark.parametrize(
    ("word", "frac", "limit_mv"),
    [(24, 20, 1.2), (28, 24, 0.12)],
)
def test_ce_amplifier_needs_24_fraction_bits_as_the_linear_circuits_do(word, frac, limit_mv):
    """1 mV off with 20 fraction bits, 0.09 mV with 24 (difference form): the same
    finding as for the fine time steps of the linear circuits (docs/13)."""
    links = part_links(CE_AMPLIFIER, RATE, 0.5)
    wave = simulate(CE_AMPLIFIER, amplifier_inputs, 289, 128, 4, link_ohm=links)
    fmt = FixedFormat(word_bits=word, frac_bits=frac, net_form="difference")

    fixed = simulate_fixed(CE_AMPLIFIER, amplifier_inputs, 289, 128, 4, fmt)

    assert 1e3 * np.abs(fixed.output - wave).max() < limit_mv
