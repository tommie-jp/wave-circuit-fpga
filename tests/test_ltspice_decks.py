"""LTspice decks are written from the same netlist and input the simulators get.

LTspice solves the analog circuit with a fine step, so the trapezoid reference at 48 kHz
differs from it by the coarseness of the step. Halving the step must divide the
difference by about 4; then the difference is the step, not an error of the netlist.
"""

import math
from dataclasses import replace

import numpy as np
import pytest

from experiments.ltspice_decks import ALL_CASES, CASES, CRYSTAL_RADIO_CASE, SPICE_DIR, deck_of
from experiments.ltspice_export import _on_grid
from wavesim.fixture import warped_hz
from wavesim.float_sim import simulate
from wavesim.ltspice import deck, sample_waveform
from wavesim.netlist import CE_AMPLIFIER, DEFAULT_SAMPLE_RATE_HZ, DETECTOR, Part
from wavesim.reference import simulate_mna
from wavesim.signals import (
    CRYSTAL_RADIO_EXPRESSION,
    STATION_HZ,
    amplifier_inputs,
    crystal_radio_volts,
    oversampled,
    unit_step,
)

FS = DEFAULT_SAMPLE_RATE_HZ
FACTORS = (1, 2, 4)  # beyond 4 the 1 us step of LTspice itself shows (about 0.01 mV)
BY_NAME = {case.name: case for case in CASES}
EVERY_DECK = {case.name: case for case in ALL_CASES}
LINEAR_NAMES = [name for name in BY_NAME if "-d-" not in name]

# name: the largest |reference - LTspice| in mV at 48 kHz and at 192 kHz
EXPECTED_MV = {
    "vna-series-c-step": (0.314, 0.022),
    "vna-shunt-l-sine": (0.180, 0.0116),
    "vna-lc-series-sine": (0.398, 0.0245),
}


def test_deck_lists_every_part_and_the_input_as_straight_lines():
    net = (
        Part("Vs", "V", 1, 0, 50.0),
        Part("X1", "L", 1, 2, 1e-3),
        Part("X2", "C", 2, 0, 1e-6),
        Part("RL", "R", 2, 0, 600.0),
    )

    lines = deck(net, unit_step, 3, FS, output_node=2, title="demo").splitlines()

    assert lines == [
        "* demo",
        "VVs Vs_src 0 PWL(0 0 2.08333333e-05 1 4.16666667e-05 1)",
        "RVs Vs_src n1 50",
        "LX1 n1 out 0.001 Rser=0",
        "CX2 out 0 1e-06",
        "RRL out 0 600",
        ".options plotwinsize=0",
        ".tran 0 4.16666667e-05 0 1e-06",
        ".end",
    ]


def test_deck_writes_a_diode_as_the_bare_shockley_equation():
    lines = deck(DETECTOR, unit_step, 3, FS, output_node=2, title="demo").splitlines()

    assert "DD1 n1 out DX" in lines
    assert ".model DX D(Is=1e-09 N=1.8)" in lines
    assert not any(line.startswith(".temp") for line in lines)  # 27 C is LTspice's default


def test_deck_writes_a_circuit_with_a_transistor_and_two_sources():
    lines = deck(CE_AMPLIFIER, amplifier_inputs, 3, FS, output_node=4, title="demo").splitlines()

    assert "QQ1 out n3 n5 QX" in lines
    assert lines[3].startswith("VVcc Vcc_src 0 PWL(0 0 2.08333333e-05 9 ")


@pytest.mark.parametrize("name", EVERY_DECK)
def test_committed_deck_is_what_the_script_writes(name):
    assert (SPICE_DIR / f"{name}.cir").read_text() == deck_of(EVERY_DECK[name])


def _distance_mv(name: str, factor: int) -> float:
    case = BY_NAME[name]
    rate = FS * factor
    count = (case.samples - 1) * factor + 1
    reference = simulate_mna(
        case.net, oversampled(case.signal, factor), count, case.node, sample_rate_hz=rate
    )
    return 1e3 * float(np.abs(reference - sample_waveform(name, count, rate)).max())


@pytest.mark.parametrize("name", LINEAR_NAMES)
def test_difference_to_ltspice_falls_by_4_when_the_step_is_halved(name):
    distances = [_distance_mv(name, factor) for factor in FACTORS]

    at_48_khz, at_192_khz = EXPECTED_MV[name]
    assert distances[0] == pytest.approx(at_48_khz, rel=0.02)
    assert distances[-1] == pytest.approx(at_192_khz, rel=0.05)
    assert distances[0] / distances[1] == pytest.approx(4.0, abs=0.1)
    assert 3.4 < distances[1] / distances[2] < 4.2


def test_every_source_gets_its_own_input_and_oversampling_keeps_them_apart():
    net = (Part("Va", "V", 1, 0, 50.0), Part("Vb", "V", 2, 0, 1.0), Part("R1", "R", 1, 2, 1e3))

    def two_inputs(n: int) -> tuple[float, float]:
        return 0.1 * n, 9.0

    lines = deck(net, two_inputs, 2, FS, output_node=2, title="demo").splitlines()

    assert lines[1] == "VVa Va_src 0 PWL(0 0 2.08333333e-05 0.1)"
    assert lines[3] == "VVb Vb_src 0 PWL(0 9 2.08333333e-05 9)"
    assert oversampled(two_inputs, 4)(6) == pytest.approx((0.15, 9.0))
    assert oversampled(unit_step, 4)(1) == pytest.approx(0.25)


# --- The crystal radio (docs/13, stage 5) ---------------------------------------------

RADIO = CRYSTAL_RADIO_CASE
RADIO_SPAN_S = (RADIO.samples - 1) / RADIO.sample_rate_hz


def _radio_signal(rate: float):
    return lambda n: crystal_radio_volts(n / rate)


def _radio_distance_mv(net, factor: int = 1) -> float:
    """Largest |trapezoid reference - LTspice| over the 0.25 ms, at ``factor`` x 20 MHz."""
    rate = RADIO.sample_rate_hz * factor
    count = round(RADIO_SPAN_S * rate) + 1
    reference = simulate_mna(net, _radio_signal(rate), count, RADIO.node, sample_rate_hz=rate)
    return 1e3 * float(np.abs(reference - sample_waveform(RADIO.name, count, rate)).max())


def test_the_expression_ltspice_gets_is_the_signal_the_simulators_get():
    for time_s in (0.0, 1.3e-7, 49.9e-6, 0.2371e-3):
        from_expression = eval(  # noqa: S307 - our own constant string
            CRYSTAL_RADIO_EXPRESSION, {"sin": math.sin, "pi": math.pi, "time": time_s}
        )
        assert from_expression == pytest.approx(crystal_radio_volts(time_s), abs=1e-12)


def test_deck_writes_an_expression_source_and_rejects_one_for_a_part_that_is_not_a_source():
    lines = deck_of(RADIO).splitlines()

    assert lines[1] == f"BVant Vant_src 0 V={CRYSTAL_RADIO_EXPRESSION}"
    assert lines[-2] == ".tran 0 0.00025 0 2.5e-09"
    with pytest.raises(ValueError, match="not sources"):
        deck(RADIO.net, RADIO.signal, 3, FS, 2, "demo", expressions={"L1": "1"})


def test_reading_on_a_grid_follows_straight_lines():
    times, volts = _on_grid([0.0, 1.0, 4.0], [0.0, 2.0, 8.0], 2.0)

    assert times == [0.0, 2.0, 4.0]
    assert volts == pytest.approx([0.0, 4.0, 8.0])


def test_crystal_radio_is_10_mv_from_ltspice_at_20_mhz_and_closes_in_with_the_step():
    """1.1 % of the 0.95 V output; a quarter at every halving of the step."""
    distances = [_radio_distance_mv(RADIO.net, factor) for factor in (1, 2, 4)]

    assert distances == pytest.approx([10.47, 2.04, 0.47], rel=0.05)


def test_wave_simulator_is_as_far_from_ltspice_as_the_reference():
    signal = _radio_signal(RADIO.sample_rate_hz)

    wave = simulate(
        RADIO.net, signal, RADIO.samples, 32, RADIO.node, sample_rate_hz=RADIO.sample_rate_hz
    )

    ltspice = sample_waveform(RADIO.name, RADIO.samples, RADIO.sample_rate_hz)
    assert ltspice.max() == pytest.approx(0.949, abs=0.002)
    assert 1e3 * np.abs(wave - ltspice).max() == pytest.approx(10.47, rel=0.05)


def test_prewarping_the_tank_brings_the_radio_within_3_mv():
    """L1 and C1 scaled by 0.9971, so that the trapezoid's tank resonates at 594 kHz."""
    scale = STATION_HZ / warped_hz(STATION_HZ, RADIO.sample_rate_hz)
    prewarped = tuple(
        replace(part, value=part.value * scale) if part.name in ("L1", "C1") else part
        for part in RADIO.net
    )

    assert scale == pytest.approx(0.99710, abs=1e-5)
    assert _radio_distance_mv(prewarped) == pytest.approx(2.95, rel=0.05)
