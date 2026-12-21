"""Stages 0 and 1 of docs/13: the virtual VNA fixture alone, then one R, C or L in it.

Three comparisons, each with its own cause of error:
formula <-> simulate_mna (the trapezoidal rule), simulate_mna <-> wave simulator (ticks),
wave simulator <-> integer model (rounding).
"""

import numpy as np
import pytest

from wavesim.convergence import ticks_needed
from wavesim.fixed_sim import FixedFormat, simulate_fixed
from wavesim.fixture import (
    Fixture,
    impedance,
    open_fixture,
    series_fixture,
    series_s11,
    series_s21,
    shunt_fixture,
    shunt_s11,
    shunt_s21,
    through_fixture,
    warped_hz,
)
from wavesim.float_sim import simulate
from wavesim.measure import sine_phasor
from wavesim.netlist import DEFAULT_SAMPLE_RATE_HZ, validate
from wavesim.reference import simulate_mna
from wavesim.signals import sine, step

FS = DEFAULT_SAMPLE_RATE_HZ
Z0 = 50.0
INPUT_V = 0.5  # 1 V would push the series inductor past the 24-bit word (docs/13)
LSB_V = 2.0**-20  # one LSB of the default integer format

# Every frequency divides 48 kHz, so one period is a whole number of samples.
FREQUENCIES_HZ = (20, 50, 100, 200, 500, 1000, 2000, 4000, 8000, 12000, 16000)
SETTLE_SAMPLES = 480  # 10 ms: 63 time constants of the 1 kHz corners below
STEP_SAMPLES = 300

# name: (arrangement, kind, value, DC output for a 0.5 V step, ticks for 24 bits).
# C and L put the corner at 1 kHz with Z0 = 50 Ohm (docs/13, "Z0 の値").
DUTS = {
    "series R": ("series", "R", 50.0, INPUT_V / 3.0, 25),
    "shunt R": ("shunt", "R", 50.0, INPUT_V / 3.0, 2),
    "series C": ("series", "C", 1.59e-6, 0.0, 131),
    "shunt C": ("shunt", "C", 6.37e-6, INPUT_V / 2.0, 2),
    "series L": ("series", "L", 15.9e-3, INPUT_V / 2.0, 6),
    "shunt L": ("shunt", "L", 3.98e-3, 0.0, 2),
}
REACTIVE = [name for name, dut in DUTS.items() if dut[1] in "CL"]


def _fixture(name: str, z0: float = Z0, scale: float = 1.0) -> Fixture:
    """``scale`` multiplies the impedance of the DUT (a capacitor gets 1 / scale)."""
    arrangement, kind, value, _, _ = DUTS[name]
    value = value / scale if kind == "C" else value * scale
    build = series_fixture if arrangement == "series" else shunt_fixture
    return build(kind, value, z0)


def _formulas(name: str, freq_hz: float) -> tuple[complex, complex]:
    """(S21, S11) of the analog circuit at the frequency the trapezoidal rule maps to."""
    arrangement, kind, value, _, _ = DUTS[name]
    z = impedance(kind, value, warped_hz(freq_hz, FS))
    if arrangement == "series":
        return series_s21(z, Z0), series_s11(z, Z0)
    return shunt_s21(z, Z0), shunt_s11(z, Z0)


def _measured(fixture: Fixture, freq_hz: int, run) -> tuple[complex, complex]:
    """(S21, S11) read from the settled sine response; ``run(net, signal, count, node)``."""
    period = round(FS / freq_hz)
    settle = -(-SETTLE_SAMPLES // period) * period
    measure = max(period, 48)
    signal = sine(freq_hz, INPUT_V, FS)
    count = settle + measure
    source = sine_phasor(np.array([signal(n) for n in range(settle, count)]), freq_hz, FS)

    def phasor(node: int) -> complex:
        return sine_phasor(run(fixture.net, signal, count, node)[settle:], freq_hz, FS)

    return fixture.s21(phasor(fixture.output_node), source), fixture.s11(
        phasor(fixture.input_node), source
    )


def _mna(net, signal, count, node):
    return simulate_mna(net, signal, count, node)


# --- Stage 0: the fixture alone -------------------------------------------------------


def test_through_passes_half_of_the_source_in_every_model():
    fixture = through_fixture(Z0)
    args = (fixture.net, step(INPUT_V), 10)

    mna = simulate_mna(*args, fixture.output_node)
    wave = simulate(*args, ticks=2, observe_node=fixture.output_node)
    fixed = simulate_fixed(*args, ticks=2, observe_node=fixture.output_node)

    assert mna[1:] == pytest.approx(INPUT_V / 2.0, abs=1e-15)
    assert wave[1:] == pytest.approx(INPUT_V / 2.0, abs=1e-15)
    assert (fixed.output[1:] == INPUT_V / 2.0).all()  # exactly 262144 LSB


def test_open_fixture_passes_nothing():
    fixture = open_fixture(Z0)

    wave = simulate(fixture.net, step(INPUT_V), 10, ticks=2, observe_node=fixture.output_node)

    assert (wave == 0.0).all()


def test_a_short_cannot_be_written_but_10_milliohm_can():
    with pytest.raises(ValueError, match="value must be positive"):
        validate(shunt_fixture("R", 0.0, Z0).net)

    fixture = shunt_fixture("R", 0.01, Z0)
    wave = simulate(fixture.net, step(INPUT_V), 10, ticks=2, observe_node=fixture.output_node)

    expected = INPUT_V / 2.0 * abs(shunt_s21(0.01, Z0))
    assert wave[1:] == pytest.approx(expected, abs=1e-15)


def test_fixture_rejects_a_bad_z0():
    with pytest.raises(ValueError, match="z0 must be positive"):
        series_fixture("R", 50.0, 0.0)


# --- Stage 1, comparison 1: formula <-> simulate_mna ----------------------------------


@pytest.mark.parametrize("name", DUTS)
def test_step_settles_at_the_dc_value(name):
    fixture = _fixture(name)

    wave = simulate_mna(fixture.net, step(INPUT_V), STEP_SAMPLES, fixture.output_node)

    assert wave[-1] == pytest.approx(DUTS[name][3], abs=1e-12)


@pytest.mark.parametrize("freq_hz", FREQUENCIES_HZ)
@pytest.mark.parametrize("name", DUTS)
def test_sine_response_matches_the_formula_at_the_warped_frequency(name, freq_hz):
    s21, s11 = _measured(_fixture(name), freq_hz, _mna)

    expected_s21, expected_s11 = _formulas(name, freq_hz)
    assert abs(s21 - expected_s21) < 1e-9
    assert abs(s11 - expected_s11) < 1e-9


def test_the_analog_formula_is_21_percent_off_at_12_khz():
    """Without the frequency warp the shunt capacitor reads 21 % low (docs/13)."""
    s21, _ = _measured(_fixture("shunt C"), 12000, _mna)

    analog = shunt_s21(impedance("C", DUTS["shunt C"][2], 12000.0), Z0)

    assert abs(s21) / abs(analog) - 1.0 == pytest.approx(-0.2136, abs=1e-3)


@pytest.mark.parametrize("freq_hz", (500, 1000, 4000))
@pytest.mark.parametrize("name", REACTIVE)
def test_lossless_parts_neither_add_nor_remove_power(name, freq_hz):
    s21, s11 = _measured(_fixture(name), freq_hz, _mna)

    assert abs(s21) ** 2 + abs(s11) ** 2 == pytest.approx(1.0, abs=1e-9)


# --- Stage 1, comparison 2: simulate_mna <-> wave simulator ---------------------------


@pytest.mark.parametrize("name", DUTS)
def test_ticks_for_24_bits(name):
    assert ticks_needed(_fixture(name).net).for_24_bits == DUTS[name][4]


@pytest.mark.parametrize("signal", (step(INPUT_V), sine(1000, INPUT_V, FS)), ids=("step", "sine"))
@pytest.mark.parametrize("name", DUTS)
def test_wave_simulator_matches_mna_once_the_waves_settle(name, signal):
    fixture = _fixture(name)
    # ticks_needed watches the node voltages; the state a C or L carries to the next
    # sample settles one tick later (see the test below). 3 to 222 ticks.
    ticks = ticks_needed(fixture.net).for_1e12 + 1

    wave = simulate(
        fixture.net, signal, STEP_SAMPLES, ticks=ticks, observe_node=fixture.output_node
    )

    mna = simulate_mna(fixture.net, signal, STEP_SAMPLES, fixture.output_node)
    assert np.abs(wave - mna).max() < 1e-11  # 4e-13 at most (series C)


@pytest.mark.parametrize("name", ("shunt C", "shunt L"))
def test_shunt_parts_need_3_ticks_although_the_node_settles_in_2(name):
    """After 2 ticks the node voltage is right but the state of the part is not yet."""
    fixture = _fixture(name)
    args = (fixture.net, step(INPUT_V), STEP_SAMPLES)
    mna = simulate_mna(*args, fixture.output_node)

    def error(ticks: int) -> float:
        return np.abs(simulate(*args, ticks=ticks, observe_node=fixture.output_node) - mna).max()

    assert error(2) > 1e-2  # 61 mV (C) and 14 mV (L)
    assert error(3) < 1e-14


def test_series_capacitor_is_5_mv_off_at_32_ticks():
    """The weak spot of the method: 131 ticks are needed, 32 leave 5.2 mV (docs/13)."""
    fixture = _fixture("series C")
    args = (fixture.net, step(INPUT_V), STEP_SAMPLES)

    wave = simulate(*args, ticks=32, observe_node=fixture.output_node)

    error = np.abs(wave - simulate_mna(*args, fixture.output_node)).max()
    assert error == pytest.approx(5.2e-3, abs=0.2e-3)


# --- Stage 1, comparison 3: wave simulator <-> integer model --------------------------


@pytest.mark.parametrize("signal", (step(INPUT_V), sine(1000, INPUT_V, FS)), ids=("step", "sine"))
@pytest.mark.parametrize("name", DUTS)
def test_integer_model_stays_within_32_lsb_of_the_wave_simulator(name, signal):
    fixture = _fixture(name)
    args = (fixture.net, signal, STEP_SAMPLES)
    ticks = max(32, DUTS[name][4])  # 131 for the series capacitor

    fixed = simulate_fixed(*args, ticks=ticks, observe_node=fixture.output_node)

    wave = simulate(*args, ticks=ticks, observe_node=fixture.output_node)
    assert np.abs(fixed.output - wave).max() < 32 * LSB_V  # 17.6 LSB at most (shunt C)
    assert not fixed.overflowed(FixedFormat())


def test_too_few_ticks_also_separate_the_integer_model_from_the_wave_simulator():
    """Series capacitor at 32 ticks: 530 LSB apart, although both run the same 32 ticks.

    The rounded net coefficients change how fast the waves settle, so the two models
    can only be compared once the ticks are enough (8 LSB at 131 ticks).
    """
    fixture = _fixture("series C")
    args = (fixture.net, step(INPUT_V), STEP_SAMPLES)

    fixed = simulate_fixed(*args, ticks=32, observe_node=fixture.output_node)

    wave = simulate(*args, ticks=32, observe_node=fixture.output_node)
    assert np.abs(fixed.output - wave).max() == pytest.approx(530 * LSB_V, rel=0.05)


def test_series_inductor_overflows_24_bits_with_a_1_v_step():
    fixture = _fixture("series L")

    fixed = simulate_fixed(
        fixture.net, step(1.0), STEP_SAMPLES, ticks=32, observe_node=fixture.output_node
    )

    assert fixed.overflowed(FixedFormat())
    assert fixed.bits_used == pytest.approx(24.9, abs=0.1)


@pytest.mark.parametrize("z0", (8.0, 600.0, 100e3))
@pytest.mark.parametrize("name", ("series C", "shunt L", "series R"))
def test_integer_answer_does_not_depend_on_z0(name, z0):
    """Scaling Z0 and the DUT together leaves every bit unchanged (docs/13)."""
    signal = sine(1000, INPUT_V, FS)

    def run(fixture: Fixture) -> np.ndarray:
        return simulate_fixed(
            fixture.net, signal, STEP_SAMPLES, ticks=32, observe_node=fixture.output_node
        ).output

    assert (run(_fixture(name, z0, scale=z0 / Z0)) == run(_fixture(name))).all()
