"""Stages 2 and 3 of docs/13: several parts of one kind, LC pairs, then the linear circuits.

The same three comparisons as tests/test_vna_fixture.py:
formula <-> simulate_mna, simulate_mna <-> wave simulator, wave simulator <-> integer model.
The circuits that are not a fixture have no formula; the frequency-domain reference
(``ac_reference.node_phasors``) takes its place.
"""

import numpy as np
import pytest

from wavesim.ac_reference import node_phasors
from wavesim.convergence import ticks_needed
from wavesim.fixed_sim import FixedFormat, simulate_fixed
from wavesim.fixture import (
    Fixture,
    in_parallel,
    in_series,
    measure_s_parameters,
    part,
    series_fixture,
    settled_phasors,
    shunt_fixture,
    warped_hz,
)
from wavesim.float_sim import simulate
from wavesim.netlist import (
    BRIDGE,
    DEFAULT_SAMPLE_RATE_HZ,
    DETECTOR,
    LC_LOWPASS_5,
    RC_LADDER_3,
    RINGING_BRIDGE,
    TWIN_T,
    validate,
)
from wavesim.reference import simulate_mna
from wavesim.signals import sine, step

FS = DEFAULT_SAMPLE_RATE_HZ
LSB_V = 2.0**-20
# 20 Hz and 50 Hz are left to tests/test_vna_fixture.py: their periods are long and slow to run.
FREQUENCIES_HZ = (100, 200, 500, 1000, 2000, 4000, 8000, 12000, 16000)
SAMPLES = 150


def _r(ohm: float):
    return part("R", ohm)


def _c(farad: float):
    return part("C", farad)


def _l(henry: float):
    return part("L", henry)


# --- Stage 2: several parts of one kind ---------------------------------------------
# Each DUT adds up to the single part of stage 1 (25 Ohm x 2 in series = 50 Ohm, ...).

STAGE_2_V = 0.5
# name: (fixture, the single part it equals, ticks for 24 bits)
STAGE_2 = {
    "series R x2": (series_fixture(in_series(_r(25.0), _r(25.0))), series_fixture(_r(50.0)), 82),
    "series R x4": (series_fixture(in_series(*[_r(12.5)] * 4)), series_fixture(_r(50.0)), 313),
    "shunt R x2": (shunt_fixture(in_parallel(_r(100.0), _r(100.0))), shunt_fixture(_r(50.0)), 2),
    "shunt R x4": (shunt_fixture(in_parallel(*[_r(200.0)] * 4)), shunt_fixture(_r(50.0)), 2),
    "series C x2": (
        series_fixture(in_series(_c(3.18e-6), _c(3.18e-6))),
        series_fixture(_c(1.59e-6)),
        471,
    ),
    "shunt C x2": (
        shunt_fixture(in_parallel(_c(3.185e-6), _c(3.185e-6))),
        shunt_fixture(_c(6.37e-6)),
        3,
    ),
    "series L x2": (
        series_fixture(in_series(_l(7.95e-3), _l(7.95e-3))),
        series_fixture(_l(15.9e-3)),
        14,
    ),
    "shunt L x2": (
        shunt_fixture(in_parallel(_l(7.96e-3), _l(7.96e-3))),
        shunt_fixture(_l(3.98e-3)),
        3,
    ),
}

# --- Stage 3: an inductor and a capacitor that resonate at 1 kHz ---------------------

STAGE_3_V = 0.25  # 0.5 V would push the inductor past the 24-bit word
LC_SETTLE_SAMPLES = 1920  # 40 ms: the shunt series pair rings with a time constant of 1.3 ms
_L1, _C1 = _l(15.9e-3), _c(1.59e-6)
# name: (fixture, ticks for 24 bits)
STAGE_3 = {
    "series arm, LC in series": (series_fixture(in_series(_L1, _C1)), 244),  # passes 1 kHz
    "series arm, LC in parallel": (series_fixture(in_parallel(_L1, _C1)), 133),  # stops 1 kHz
    "shunt arm, LC in parallel": (shunt_fixture(in_parallel(_L1, _C1)), 3),  # passes 1 kHz
    "shunt arm, LC in series": (shunt_fixture(in_series(_L1, _C1)), 6),  # stops 1 kHz
}

# name: (fixture, input volts, ticks for 24 bits, largest integer-model error in LSB,
# samples to settle)
FIXTURES = {
    **{name: (fix, STAGE_2_V, ticks, 32, 480) for name, (fix, _, ticks) in STAGE_2.items()},
    **{
        name: (fix, STAGE_3_V, ticks, 200, LC_SETTLE_SAMPLES)
        for name, (fix, ticks) in STAGE_3.items()
    },
}


def test_series_items_get_their_own_nodes_and_parallel_items_share_two():
    series = series_fixture(in_series(_r(1.0), in_parallel(_c(1e-6), _l(1e-3)), _r(2.0))).net
    shunt = shunt_fixture(in_series(_r(1.0), _c(1e-6))).net

    validate(series)
    validate(shunt)
    assert [(p.kind, p.pos, p.neg) for p in series[1:-1]] == [
        ("R", 1, 3),
        ("C", 3, 4),
        ("L", 3, 4),
        ("R", 4, 2),
    ]
    assert [(p.kind, p.pos, p.neg) for p in shunt[1:-1]] == [("R", 1, 2), ("C", 2, 0)]


def test_a_group_needs_two_items():
    with pytest.raises(ValueError, match="two items or more"):
        in_series(_r(1.0))
    with pytest.raises(ValueError, match="two items or more"):
        in_parallel(_r(1.0))


# --- Comparison 1: formula <-> simulate_mna ------------------------------------------


@pytest.mark.parametrize("freq_hz", FREQUENCIES_HZ)
@pytest.mark.parametrize("name", FIXTURES)
def test_sine_response_matches_the_formula_at_the_warped_frequency(name, freq_hz):
    fixture, volts, _, _, settle = FIXTURES[name]

    measured = measure_s_parameters(fixture, simulate_mna, freq_hz, volts, FS, settle)

    expected = fixture.formula(warped_hz(freq_hz, FS))
    assert abs(measured.s21 - expected.s21) < 1e-9
    assert abs(measured.s11 - expected.s11) < 1e-9


@pytest.mark.parametrize("name", STAGE_2)
def test_split_parts_answer_like_the_single_part(name):
    split, single, _ = STAGE_2[name]
    signal = sine(1000, STAGE_2_V, FS)

    wave = simulate_mna(split.net, signal, SAMPLES, split.output_node)

    assert wave == pytest.approx(
        simulate_mna(single.net, signal, SAMPLES, single.output_node), abs=1e-12
    )


@pytest.mark.parametrize(
    ("name", "s21_at_1_khz"),
    [
        ("series arm, LC in series", 1.0),
        ("series arm, LC in parallel", 0.0),
        ("shunt arm, LC in parallel", 1.0),
        ("shunt arm, LC in series", 0.0),
    ],
)
def test_lc_pairs_pass_or_stop_1_khz(name, s21_at_1_khz):
    fixture, _ = STAGE_3[name]

    measured = measure_s_parameters(fixture, simulate_mna, 1000, STAGE_3_V, FS, LC_SETTLE_SAMPLES)

    assert abs(measured.s21) == pytest.approx(s21_at_1_khz, abs=0.01)  # 1.59 uF is rounded


@pytest.mark.parametrize("freq_hz", (500, 1000, 4000))
@pytest.mark.parametrize("name", STAGE_3)
def test_lc_pairs_neither_add_nor_remove_power(name, freq_hz):
    fixture, _ = STAGE_3[name]

    s21, s11 = measure_s_parameters(
        fixture, simulate_mna, freq_hz, STAGE_3_V, FS, LC_SETTLE_SAMPLES
    )

    assert abs(s21) ** 2 + abs(s11) ** 2 == pytest.approx(1.0, abs=1e-9)


# --- Comparison 2: simulate_mna <-> wave simulator -----------------------------------


@pytest.mark.parametrize("name", FIXTURES)
def test_ticks_for_24_bits(name):
    fixture, _, ticks, _, _ = FIXTURES[name]

    assert ticks_needed(fixture.net).for_24_bits == ticks


@pytest.mark.parametrize("name", FIXTURES)
def test_wave_simulator_matches_mna_once_the_waves_settle(name):
    fixture, volts, _, _, _ = FIXTURES[name]
    args = (fixture.net, step(volts), SAMPLES)
    ticks = ticks_needed(fixture.net).for_1e12  # 2 to 817

    wave = simulate(*args, ticks=ticks, observe_node=fixture.output_node)

    mna = simulate_mna(*args, fixture.output_node)
    assert np.abs(wave - mna).max() < 2e-11  # 1.4e-12 at most (series C x2)


@pytest.mark.parametrize(
    ("name", "error_mv"),
    [("series R x4", 41.2), ("series C x2", 90.6)],
)
def test_series_chains_are_far_off_at_32_ticks(name, error_mv):
    """Parts in series with no path to ground on the way: the weak spot of the method."""
    fixture, volts, _, _, _ = FIXTURES[name]
    args = (fixture.net, step(volts), SAMPLES)

    fixed = simulate_fixed(*args, ticks=32, observe_node=fixture.output_node)

    error = np.abs(fixed.output - simulate_mna(*args, fixture.output_node)).max()
    assert error == pytest.approx(error_mv * 1e-3, rel=0.01)


# --- Comparison 3: wave simulator <-> integer model ----------------------------------


@pytest.mark.parametrize("name", FIXTURES)
def test_integer_model_stays_close_to_the_wave_simulator(name):
    """Within 32 LSB for parts of one kind, within 200 LSB for the resonating LC pairs."""
    fixture, volts, needed, limit_lsb, _ = FIXTURES[name]
    args = (fixture.net, sine(1000, volts, FS), SAMPLES)
    ticks = max(32, needed)

    fixed = simulate_fixed(*args, ticks=ticks, observe_node=fixture.output_node)

    wave = simulate(*args, ticks=ticks, observe_node=fixture.output_node)
    assert np.abs(fixed.output - wave).max() < limit_lsb * LSB_V
    assert not fixed.overflowed(FixedFormat())


def test_two_shunt_capacitors_give_the_same_bits_as_one():
    split, single, _ = STAGE_2["shunt C x2"]
    signal = sine(1000, STAGE_2_V, FS)

    def run(fixture: Fixture) -> np.ndarray:
        return simulate_fixed(
            fixture.net, signal, 500, ticks=64, observe_node=fixture.output_node
        ).output

    assert (run(split) == run(single)).all()


# --- The linear circuits that are not a fixture --------------------------------------

LINEAR_V = 0.5
# name: (netlist, output node, samples to settle, largest integer-model error in LSB)
LINEAR = {
    "rc-ladder-3": (RC_LADDER_3, 4, 960, 64),
    "twin-t": (TWIN_T, 4, 960, 64),
    "lc-lowpass-5": (LC_LOWPASS_5, 3, 960, 32),
    "bridge": (BRIDGE, 2, 960, 32),
    "ringing-bridge": (RINGING_BRIDGE, 3, 2400, 256),  # rings at 1.6 kHz for a long time
}


@pytest.mark.parametrize("freq_hz", FREQUENCIES_HZ)
@pytest.mark.parametrize("name", LINEAR)
def test_linear_circuits_match_the_frequency_domain_reference(name, freq_hz):
    net, node, settle, _ = LINEAR[name]

    (measured,) = settled_phasors(net, (node,), simulate_mna, freq_hz, LINEAR_V, FS, settle)

    assert abs(measured - node_phasors(net, warped_hz(freq_hz, FS))[node]) < 1e-12


@pytest.mark.parametrize("name", LINEAR)
def test_linear_circuits_in_the_wave_simulator_match_mna(name):
    net, node, _, _ = LINEAR[name]
    args = (net, step(LINEAR_V), SAMPLES)
    ticks = ticks_needed(net).for_1e12  # 12 to 70

    wave = simulate(*args, ticks=ticks, observe_node=node)

    assert np.abs(wave - simulate_mna(*args, node)).max() < 1e-11


@pytest.mark.parametrize("name", LINEAR)
def test_linear_circuits_in_the_integer_model_stay_close_to_the_wave_simulator(name):
    net, node, _, limit_lsb = LINEAR[name]
    args = (net, sine(1000, LINEAR_V, FS), 300)
    ticks = max(32, ticks_needed(net).for_24_bits)

    fixed = simulate_fixed(*args, ticks=ticks, observe_node=node)

    assert np.abs(fixed.output - simulate(*args, ticks=ticks, observe_node=node)).max() < (
        limit_lsb * LSB_V
    )
    assert not fixed.overflowed(FixedFormat())


# --- The frequency-domain reference itself -------------------------------------------


@pytest.mark.parametrize("name", FIXTURES)
def test_frequency_domain_reference_agrees_with_the_fixture_formula(name):
    fixture, _, _, _, _ = FIXTURES[name]

    phasors = node_phasors(fixture.net, 1234.5)

    expected = fixture.formula(1234.5)
    assert 2.0 * phasors[fixture.output_node] == pytest.approx(expected.s21, abs=1e-12)
    assert 2.0 * phasors[fixture.input_node] - 1.0 == pytest.approx(expected.s11, abs=1e-12)


def test_frequency_domain_reference_rejects_diodes_and_a_bad_frequency():
    with pytest.raises(ValueError, match="linear parts only"):
        node_phasors(DETECTOR, 1000.0)
    with pytest.raises(ValueError, match="freq_hz must be positive"):
        node_phasors(BRIDGE, 0.0)
