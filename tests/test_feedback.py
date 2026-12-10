"""Circuits with positive feedback settle too, on the answer LTspice gives (docs/07)."""

import numpy as np
import pytest

from wavesim.float_sim import simulate
from wavesim.ltspice import load_waveform, sample_waveform
from wavesim.measure import oscillation_hz, switching_inputs
from wavesim.netlist import ASTABLE, COLPITTS, DEFAULT_SAMPLE_RATE_HZ, SCHMITT
from wavesim.reference import simulate_mna
from wavesim.signals import schmitt_inputs, supply_only

RATE = DEFAULT_SAMPLE_RATE_HZ
SWITCH_LEVEL_V = 4.5
EDGE_GUARD_SAMPLES = 24  # the two simulators switch a few samples apart


def _ltspice_oscillation(name):
    time, voltage = load_waveform(name)
    late = voltage[time > time[-1] / 2.0]
    return oscillation_hz(late, 1.0 / (time[1] - time[0])), late.min(), late.max()


def test_schmitt_trigger_switches_where_ltspice_does():
    samples = 2400
    vin = np.array([schmitt_inputs(n)[0] for n in range(samples)])
    ltspice = sample_waveform("schmitt", samples, RATE)
    calm = np.ones(samples, dtype=bool)
    for k in np.flatnonzero((ltspice[1:] > SWITCH_LEVEL_V) != (ltspice[:-1] > SWITCH_LEVEL_V)):
        calm[max(0, k - EDGE_GUARD_SAMPLES) : k + EDGE_GUARD_SAMPLES + 1] = False

    wave = simulate(SCHMITT, schmitt_inputs, samples, 32, 7, match_transistor_links=True)

    upper, lower = switching_inputs(vin, wave, SWITCH_LEVEL_V)
    upper_lt, lower_lt = switching_inputs(vin, ltspice, SWITCH_LEVEL_V)
    # read on the 48 kHz grid, where one sample of the triangle is 4.2 mV
    assert (upper_lt, lower_lt) == pytest.approx((3.858, 2.046), abs=1e-3)
    assert upper == pytest.approx(upper_lt, abs=5e-3)
    assert lower == pytest.approx(lower_lt, abs=5e-3)
    assert np.abs(wave - ltspice)[calm].max() < 1e-3


def test_astable_multivibrator_runs_at_the_ltspice_frequency():
    samples = 2400
    hz_lt, low_lt, high_lt = _ltspice_oscillation("astable")

    wave = simulate(ASTABLE, supply_only, samples, 64, 2, match_transistor_links=True)

    late = wave[samples // 2 :]
    assert hz_lt == pytest.approx(141.1, abs=0.2)
    assert oscillation_hz(late, RATE) == pytest.approx(hz_lt, rel=0.03)
    assert late.min() == pytest.approx(low_lt, abs=0.05)
    assert late.max() == pytest.approx(high_lt, abs=0.05)


def test_colpitts_oscillator_follows_the_reference():
    samples = 2400
    reference = simulate_mna(COLPITTS, supply_only, samples, observe_node=3)

    wave = simulate(COLPITTS, supply_only, samples, 64, 3, match_transistor_links=True)

    assert np.abs(wave - reference)[:96].max() < 1e-4  # the first 2 ms, before the phases drift
    late, late_ref = wave[samples // 2 :], reference[samples // 2 :]
    assert oscillation_hz(late, RATE) == pytest.approx(oscillation_hz(late_ref, RATE), rel=2e-3)
    assert late.max() - late.min() == pytest.approx(late_ref.max() - late_ref.min(), rel=0.02)


def test_colpitts_at_48_khz_runs_a_third_of_a_percent_below_ltspice():
    """The trapezoidal rule at a fixed 48 kHz step lowers a 1.5 kHz oscillation by 0.33 %."""
    hz_lt, _, _ = _ltspice_oscillation("colpitts")
    reference = simulate_mna(COLPITTS, supply_only, 4800, observe_node=3)[2400:]

    assert hz_lt == pytest.approx(1519.6, abs=0.5)
    assert oscillation_hz(reference, RATE) / hz_lt == pytest.approx(1.0 - 0.0033, abs=1e-3)


@pytest.mark.parametrize(
    ("net", "signal", "node"),
    [(SCHMITT, schmitt_inputs, 7), (ASTABLE, supply_only, 2)],
    ids=["schmitt", "astable"],
)
def test_the_spice_style_reference_gives_up_where_the_circuit_snaps(net, signal, node):
    """Plain Newton on the whole circuit does not converge at the jump; the ticks do."""
    with pytest.raises(RuntimeError, match="did not converge"):
        simulate_mna(net, signal, 2400, observe_node=node)
