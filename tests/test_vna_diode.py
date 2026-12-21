"""Stage 4 of docs/13: one diode in the virtual VNA fixture.

The fixture with a diode has no capacitor or inductor, so the answer at each sample
depends on the input at that sample alone. The trapezoidal rule then adds no error:
the reference and LTspice agree to a microvolt, and what is left to check is the wave
simulator's ticks. The integer model does not handle diodes yet.
"""

import numpy as np
import pytest

from experiments.diode_links import links_for, matched_diode_links, run
from experiments.ltspice_decks import CASES
from wavesim.diode import DiodeModel
from wavesim.fixture import diode, in_series, part, series_fixture, shunt_fixture
from wavesim.float_sim import WaveNetwork, simulate
from wavesim.ltspice import sample_waveform
from wavesim.netlist import DEFAULT_SAMPLE_RATE_HZ, DETECTOR, DOUBLER
from wavesim.reference import simulate_mna
from wavesim.signals import detector_sine, oversampled, sine, step

FS = DEFAULT_SAMPLE_RATE_HZ
MODEL = DiodeModel()
DIODE_CASES = {case.name: case for case in CASES if "-d-" in case.name}


def _crossing(f, low: float, high: float) -> float:
    """Where the increasing function ``f`` crosses 0, by bisection."""
    for _ in range(200):
        middle = (low + high) / 2.0
        low, high = (middle, high) if f(middle) < 0.0 else (low, middle)
    return (low + high) / 2.0


def _series_output(volts: float, z0: float) -> float:
    """Load voltage: the source drives 2 x Z0 and the diode in one loop."""
    drop = _crossing(lambda v: v + 2.0 * z0 * MODEL.current(v) - volts, -abs(volts), abs(volts))
    return z0 * MODEL.current(drop)


def _shunt_output(volts: float, z0: float) -> float:
    """Node voltage: the current through Z0 feeds the load Z0 and the diode."""
    return _crossing(
        lambda v: v / z0 + MODEL.current(v) - (volts - v) / z0, -abs(volts), abs(volts)
    )


def test_diode_is_placed_anode_first_and_can_be_reversed():
    forward = series_fixture(in_series(part("R", 1.0), diode())).net
    reverse = shunt_fixture(diode(reverse=True)).net

    assert [(p.kind, p.pos, p.neg) for p in forward[1:-1]] == [("R", 1, 3), ("D", 3, 2)]
    assert [(p.kind, p.pos, p.neg) for p in reverse[1:-1]] == [("D", 0, 1)]
    with pytest.raises(ValueError, match="no impedance"):
        series_fixture(diode()).formula(1000.0)


# --- Comparison 1: the diode equation and LTspice <-> simulate_mna -------------------


@pytest.mark.parametrize("z0", (50.0, 1000.0))
@pytest.mark.parametrize("volts", (-2.0, -0.5, 0.3, 0.5, 1.0, 2.0))
def test_dc_output_satisfies_the_diode_equation(volts, z0):
    series, shunt = series_fixture(diode(), z0), shunt_fixture(diode(), z0)

    series_v = simulate_mna(series.net, step(volts), 3, series.output_node)[-1]
    shunt_v = simulate_mna(shunt.net, step(volts), 3, shunt.output_node)[-1]

    assert series_v == pytest.approx(_series_output(volts, z0), abs=1e-12)
    assert shunt_v == pytest.approx(_shunt_output(volts, z0), abs=1e-12)


@pytest.mark.parametrize("name", DIODE_CASES)
def test_reference_and_ltspice_agree_to_2_microvolts(name):
    """No C or L, so no error from the step: 0.6 uV at most, at 48 kHz and at 192 kHz alike."""
    case = DIODE_CASES[name]

    reference = simulate_mna(case.net, case.signal, case.samples, case.node)

    assert np.abs(reference - sample_waveform(name, case.samples, FS)).max() < 2e-6
    count = (case.samples - 1) * 4 + 1
    finer = simulate_mna(
        case.net, oversampled(case.signal, 4), count, case.node, sample_rate_hz=FS * 4
    )
    assert np.abs(finer - sample_waveform(name, count, FS * 4)).max() < 2e-5


def test_a_reversed_diode_mirrors_the_answer():
    forward, reverse = series_fixture(diode()), series_fixture(diode(reverse=True))
    signal = sine(1000.0, 2.0, FS)

    mirrored = simulate_mna(reverse.net, lambda n: -signal(n), 96, reverse.output_node)

    assert mirrored == pytest.approx(
        -simulate_mna(forward.net, signal, 96, forward.output_node), abs=1e-12
    )


def test_output_is_not_proportional_to_the_input():
    fixture = series_fixture(diode(), 1000.0)

    small = simulate_mna(fixture.net, sine(1000.0, 0.5, FS), 96, fixture.output_node).max()
    large = simulate_mna(fixture.net, sine(1000.0, 2.0, FS), 96, fixture.output_node).max()

    assert small == pytest.approx(0.0198, abs=0.0005)  # the diode barely turns on
    assert large / small == pytest.approx(34.8, abs=0.5)  # for 4 times the input


# --- Comparison 2: simulate_mna <-> wave simulator -----------------------------------

# name: largest |wave simulator - reference| in mV at 16, 32, 64 and 128 ticks (docs/13)
TICK_ERRORS_MV = {
    "vna-series-d-50-2000mv": (2.86, 0.058, 0.0091, 0.0039),
    "vna-shunt-d-50-2000mv": (25.5, 7.05, 0.81, 0.0132),
    "vna-series-d-1000-2000mv": (0.039, 0.0136, 0.0118, 0.0089),
    "vna-shunt-d-1000-2000mv": (0.054, 0.0082, 0.0017, 0.0010),
}


@pytest.mark.parametrize("name", TICK_ERRORS_MV)
def test_wave_simulator_approaches_the_reference_with_more_ticks(name):
    case = DIODE_CASES[name]
    reference = simulate_mna(case.net, case.signal, case.samples, case.node)

    errors_mv = [
        1e3
        * np.abs(
            simulate(case.net, case.signal, case.samples, ticks=ticks, observe_node=case.node)
            - reference
        ).max()
        for ticks in (16, 32, 64, 128)
    ]

    assert errors_mv == pytest.approx(TICK_ERRORS_MV[name], rel=0.1)


def test_z0_far_from_the_diode_link_needs_many_more_ticks():
    """The diode's link is fixed at 500 Ohm: a 50 Ohm fixture is 800 times worse at 32 ticks."""
    at_50_ohm = TICK_ERRORS_MV["vna-shunt-d-50-2000mv"][1]
    at_1_kohm = TICK_ERRORS_MV["vna-shunt-d-1000-2000mv"][1]

    assert at_50_ohm / at_1_kohm > 500.0


# --- The diode's link resistance (experiments/diode_links.py) ------------------------


def test_matched_links_are_the_parallel_of_the_parts_around_each_pin():
    shunt = matched_diode_links(shunt_fixture(diode(), 50.0).net)
    detector = matched_diode_links(DETECTOR)

    assert shunt[1] == pytest.approx([25.0, 25.0])  # 50 Ohm source and load; ground pin copies
    assert detector[1].sum() == pytest.approx(153.1, abs=0.1)  # 50 Ohm, then 100 nF with 10 kOhm
    assert detector[0] == pytest.approx([25.0, 25.0])  # the source keeps port resistance / 2


def _at_32_ticks(case, rule: str) -> tuple[float, float, float]:
    """(distance to the reference in mV, largest voltage a diode sees, largest wave)."""
    net, signal, samples, node = case
    network = WaveNetwork(net, link_ohm=links_for(net, rule))
    output, seen_peak, wave_peak = run(network, signal, samples, node, 32)
    distance = 1e3 * float(np.abs(output - simulate_mna(net, signal, samples, node)).max())
    return distance, seen_peak, wave_peak


def _deck_case(name: str):
    case = DIODE_CASES[name]
    return case.net, case.signal, case.samples, case.node


def test_only_the_voltage_the_diode_sees_passes_8_v_not_the_waves():
    """500 Ohm links in a 50 Ohm fixture: a 2 V input, waves of 3.8 V, and the diode sees 13 V."""
    _, seen_peak, wave_peak = _at_32_ticks(_deck_case("vna-series-d-50-2000mv"), "500 Ohm")

    assert seen_peak == pytest.approx(13.16, abs=0.05)
    assert wave_peak == pytest.approx(3.79, abs=0.05)


def test_matching_helps_the_50_ohm_fixture_and_hurts_the_doubler():
    fixture = _deck_case("vna-shunt-d-50-2000mv")
    doubler = (DOUBLER, detector_sine, 241, 3)

    assert _at_32_ticks(fixture, "500 Ohm")[0] == pytest.approx(7.05, rel=0.05)
    assert _at_32_ticks(fixture, "matched")[0] == pytest.approx(0.012, rel=0.1)
    assert _at_32_ticks(doubler, "500 Ohm")[0] == pytest.approx(36.8, rel=0.05)
    assert _at_32_ticks(doubler, "matched")[0] == pytest.approx(147.0, rel=0.05)
    # what the doubler needs is the fix for its series capacitor (docs/13, fix A)
    assert _at_32_ticks(doubler, "500 Ohm + A")[0] == pytest.approx(0.096, rel=0.1)
