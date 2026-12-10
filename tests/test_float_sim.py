"""The wave simulator settles on the same answer as the SPICE-style reference."""

import numpy as np
import pytest

from wavesim.float_sim import simulate
from wavesim.netlist import (
    BRIDGE,
    CE_AMPLIFIER,
    CLIPPER,
    DETECTOR,
    DOUBLER,
    LC_LOWPASS_5,
    RINGING_BRIDGE,
    SUPERHET,
    SUPERHET_SAMPLE_RATE_HZ,
    TWIN_T,
    Part,
)
from wavesim.reference import simulate_mna
from wavesim.signals import (
    STATION_TONE_HZ,
    amplifier_inputs,
    detector_sine,
    radio_inputs,
    sine_plus_step,
    unit_step,
)

SAMPLES = 600


def test_bridge_matches_reference_to_rounding_error():
    wave = simulate(BRIDGE, sine_plus_step, SAMPLES, ticks=32, observe_node=2)
    reference = simulate_mna(BRIDGE, sine_plus_step, SAMPLES, observe_node=2)
    assert np.abs(wave - reference).max() < 1e-13


def test_ringing_bridge_matches_reference_after_32_ticks():
    wave = simulate(RINGING_BRIDGE, unit_step, SAMPLES, ticks=32, observe_node=3)
    reference = simulate_mna(RINGING_BRIDGE, unit_step, SAMPLES, observe_node=3)
    assert np.abs(wave - reference).max() < 1e-11
    assert reference.max() == pytest.approx(1.6496, abs=1e-4)  # overshoot of the ringing


def test_too_few_ticks_leave_a_visible_error():
    wave = simulate(BRIDGE, sine_plus_step, SAMPLES, ticks=8, observe_node=2)
    reference = simulate_mna(BRIDGE, sine_plus_step, SAMPLES, observe_node=2)
    assert 1e-6 < np.abs(wave - reference).max() < 1e-3


def test_diode_detector_matches_reference():
    wave = simulate(DETECTOR, detector_sine, 241, ticks=32, observe_node=2)
    reference = simulate_mna(DETECTOR, detector_sine, 241, observe_node=2)
    assert np.abs(wave - reference).max() < 2e-5
    assert reference.max() == pytest.approx(1.41867, abs=1e-4)


@pytest.mark.parametrize(
    ("net", "signal", "node", "ticks", "tolerance"),
    [
        (LC_LOWPASS_5, unit_step, 3, 32, 1e-13),
        (TWIN_T, unit_step, 4, 64, 1e-10),
        (CLIPPER, detector_sine, 2, 32, 1e-5),
        (DOUBLER, detector_sine, 3, 128, 2e-5),
        (CE_AMPLIFIER, amplifier_inputs, 4, 64, 1e-4),
    ],
    ids=["lc-lowpass-5", "twin-t", "clipper", "doubler", "ce-amplifier"],
)
def test_added_circuits_match_reference(net, signal, node, ticks, tolerance):
    wave = simulate(net, signal, 241, ticks=ticks, observe_node=node)
    reference = simulate_mna(net, signal, 241, observe_node=node)
    assert np.abs(wave - reference).max() < tolerance


def test_superhet_hears_594_khz_and_rejects_693_khz():
    """NHK Radio 1 Tokyo comes through; Radio 2 (693 kHz) is no different from no station."""

    def output(station_hz):
        signal = radio_inputs(station_hz, STATION_TONE_HZ)
        out = simulate_mna(
            SUPERHET, signal, 12001, observe_node=11, sample_rate_hz=SUPERHET_SAMPLE_RATE_HZ
        )
        return out[8000:]  # 0.4 ms to 0.6 ms, after the supply and the tanks have settled

    wanted, unwanted, silent = output(594e3), output(693e3), output(0.0)
    assert wanted.min() > 0.7 and wanted.max() > 2.0  # the 5 kHz tone, about 0.8 V to 2.1 V
    assert np.abs(unwanted - silent).max() < 1e-3
    assert silent.max() < 0.03


def test_one_value_per_voltage_source_is_required():
    with pytest.raises(ValueError, match="3 voltage sources"):
        simulate(SUPERHET, lambda n: (0.0, 0.0), 2, ticks=1, observe_node=11)


def test_rejects_netlist_without_ground():
    floating = (Part("Vs", "V", 1, 2, 50.0), Part("R1", "R", 1, 2, 1e3))
    with pytest.raises(ValueError, match="no ground"):
        simulate(floating, unit_step, 10, ticks=8, observe_node=1)


def test_rejects_unknown_observe_node():
    with pytest.raises(ValueError, match="observe_node"):
        simulate(BRIDGE, unit_step, 10, ticks=8, observe_node=9)
