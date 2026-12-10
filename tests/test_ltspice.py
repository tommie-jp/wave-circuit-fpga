"""Against LTspice the difference is the coarseness of the 48 kHz step, or too few ticks."""

import numpy as np

from wavesim.float_sim import simulate
from wavesim.ltspice import sample_waveform
from wavesim.netlist import (
    BRIDGE,
    CE_AMPLIFIER,
    CLIPPER,
    DEFAULT_SAMPLE_RATE_HZ,
    DETECTOR,
    DOUBLER,
    LC_LOWPASS_5,
    RC_LADDER_3,
    RESISTOR_CHAIN_4,
    RINGING_BRIDGE,
    SUPERHET,
    SUPERHET_SAMPLE_RATE_HZ,
    TWIN_T,
    node_count,
)
from wavesim.signals import amplifier_inputs, detector_sine, superhet_inputs, unit_step


def _difference(net, signal, samples, node, name, ticks=32):
    wave = simulate(net, signal, samples, ticks=ticks, observe_node=node)
    return np.abs(wave - sample_waveform(name, samples, DEFAULT_SAMPLE_RATE_HZ))


def test_bridge_step_response_is_within_3_mv():
    diff = _difference(BRIDGE, unit_step, 145, 2, "bridge")
    assert diff.max() < 3.0e-3
    assert diff[24:].max() < 5e-4  # after 0.5 ms


def test_ringing_bridge_is_within_11_mv():
    diff = _difference(RINGING_BRIDGE, unit_step, 289, 3, "ringing-bridge")
    assert diff.max() < 1.1e-2


def test_detector_is_within_10_mv():
    diff = _difference(DETECTOR, detector_sine, 241, 2, "detector")
    assert diff.max() < 1.0e-2


def test_rc_ladder_step_response_is_within_1_mv():
    last_node = node_count(RC_LADDER_3)

    diff = _difference(RC_LADDER_3, unit_step, 145, last_node, "rc-ladder-3")

    assert diff.max() < 1.0e-3


def test_resistor_chain_is_within_1_mv_at_32_ticks():
    load_node = node_count(RESISTOR_CHAIN_4)

    diff = _difference(RESISTOR_CHAIN_4, unit_step, 49, load_node, "resistor-chain-4")

    assert diff.max() < 1.0e-3
    assert diff[2:].max() < 1.0e-5  # only the first sample after the step is off


def test_resistor_chain_lags_at_8_ticks_then_catches_up():
    load_node = node_count(RESISTOR_CHAIN_4)

    diff = _difference(RESISTOR_CHAIN_4, unit_step, 49, load_node, "resistor-chain-4", ticks=8)

    # About 92 mV in practice: the waves have not settled within the first sample.
    assert diff[1] > 5.0e-2
    assert diff[8:].max() < 1.0e-5  # kept across samples, they settle a few samples later


OVERSAMPLE = 4
OVERSAMPLED_RATE = DEFAULT_SAMPLE_RATE_HZ * OVERSAMPLE
OVERSAMPLED_COUNT = 240 * OVERSAMPLE + 1


def _oversampled_sine(n: int) -> float:
    """detector_sine at 192 kHz: the 48 kHz samples joined by straight lines, like LTspice."""
    k, part = divmod(n, OVERSAMPLE)
    return detector_sine(k) + (detector_sine(k + 1) - detector_sine(k)) * part / OVERSAMPLE


def _oversampled_difference(net, node, name, ticks):
    wave = simulate(
        net,
        _oversampled_sine,
        OVERSAMPLED_COUNT,
        ticks=ticks,
        observe_node=node,
        sample_rate_hz=OVERSAMPLED_RATE,
    )
    return np.abs(wave - sample_waveform(name, OVERSAMPLED_COUNT, OVERSAMPLED_RATE))


def test_detector_gets_closer_at_192_khz():
    diff = _oversampled_difference(DETECTOR, 2, "detector", ticks=32)
    assert diff.max() < 1.0e-3


def test_lc_lowpass_is_within_13_mv():
    diff = _difference(LC_LOWPASS_5, unit_step, 145, 3, "lc-lowpass-5")
    assert diff.max() < 1.3e-2  # on the first rise, where the 5 kHz ringing is fastest
    assert diff[48:].max() < 1.0e-4  # after 1 ms


def test_twin_t_is_within_30_mv_at_32_ticks():
    diff = _difference(TWIN_T, unit_step, 145, 4, "twin-t")
    assert diff.max() < 3.0e-2  # the first sample after the step, through the capacitor path
    assert diff[48:].max() < 1.0e-4  # after 1 ms


def test_twin_t_is_off_by_more_than_100_mv_at_8_ticks():
    diff = _difference(TWIN_T, unit_step, 145, 4, "twin-t", ticks=8)
    assert diff.max() > 0.1


def test_clipper_is_within_7_mv():
    diff = _difference(CLIPPER, detector_sine, 241, 2, "clipper")
    assert diff.max() < 7.0e-3


def test_doubler_needs_64_ticks():
    at_32 = _difference(DOUBLER, detector_sine, 241, 3, "doubler", ticks=32)
    at_64 = _difference(DOUBLER, detector_sine, 241, 3, "doubler", ticks=64)
    assert at_32.max() > 3.0e-2  # about 31 mV: the output charges up too slowly
    assert at_64.max() < 1.0e-2


def test_doubler_gets_closer_at_192_khz_with_256_ticks():
    diff = _oversampled_difference(DOUBLER, 3, "doubler", ticks=256)
    assert diff.max() < 1.0e-3


def test_ce_amplifier_needs_64_ticks():
    def difference(ticks):
        wave = simulate(CE_AMPLIFIER, amplifier_inputs, 289, ticks=ticks, observe_node=4)
        return np.abs(wave - sample_waveform("ce-amplifier", 289, DEFAULT_SAMPLE_RATE_HZ))

    assert difference(64).max() < 3.0e-3
    coarse = difference(32)
    assert coarse.max() > 20e-3  # the sample in which the 9 V supply switches on
    assert coarse[2:].max() < 3.0e-3


def test_superhet_is_within_80_mv_at_20_mhz():
    """0.8 ms with 64 ticks. The difference is the 20 MHz step: the reference is as far off."""
    samples = 16001
    wave = simulate(
        SUPERHET,
        superhet_inputs,
        samples,
        ticks=64,
        observe_node=11,
        sample_rate_hz=SUPERHET_SAMPLE_RATE_HZ,
    )
    spice = sample_waveform("superhet", samples, SUPERHET_SAMPLE_RATE_HZ)
    assert np.abs(wave - spice).max() < 80e-3  # the audio output swings 0.8 V to 2.1 V
