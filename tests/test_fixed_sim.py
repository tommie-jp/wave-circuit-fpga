"""The integer model stays close to the floating-point one and does not drift."""

import math

import numpy as np
import pytest

from wavesim.fixed_sim import FixedFormat, net_coefficients, simulate_fixed
from wavesim.float_sim import WaveNetwork, simulate
from wavesim.netlist import (
    BRIDGE,
    CE_AMPLIFIER,
    DEFAULT_SAMPLE_RATE_HZ,
    DETECTOR,
    RINGING_BRIDGE,
)
from wavesim.signals import sine_plus_step, unit_step

SAMPLES = 2000


def _max_error(net, signal, node, fmt):
    fixed = simulate_fixed(net, signal, SAMPLES, ticks=16, observe_node=node, fmt=fmt)
    return np.abs(fixed.output - simulate(net, signal, SAMPLES, ticks=64, observe_node=node)).max()


def test_24_bit_words_with_18_bit_coefficients():
    assert _max_error(BRIDGE, sine_plus_step, 2, FixedFormat()) < 2.0e-5
    assert _max_error(RINGING_BRIDGE, unit_step, 3, FixedFormat()) < 2.5e-4


def test_coefficient_bits_set_the_error_floor():
    wide_word = FixedFormat(word_bits=32, frac_bits=28, coef_bits=17)
    wide_both = FixedFormat(word_bits=32, frac_bits=28, coef_bits=23)
    assert _max_error(RINGING_BRIDGE, unit_step, 3, wide_word) > 1.0e-4
    assert _max_error(RINGING_BRIDGE, unit_step, 3, wide_both) < 2.0e-6


def test_net_coefficients_sum_to_exactly_one():
    network = WaveNetwork(RINGING_BRIDGE)
    coefs = net_coefficients(network, 17)
    for node in (1, 2, 3):
        assert coefs[network.nodes == node].sum() == 1 << 17


def test_inductor_state_swings_far_beyond_the_node_voltage():
    result = simulate_fixed(RINGING_BRIDGE, unit_step, SAMPLES, ticks=16, observe_node=3)
    assert result.output.max() < 1.7
    assert result.bits_used > 23.9  # +-8 V range of the 24-bit word is used up


def test_nothing_accumulates_after_the_signal_stops():
    signal_samples = 24_000

    def burst(n: int) -> float:
        if n >= signal_samples:
            return 0.0
        t = n / DEFAULT_SAMPLE_RATE_HZ
        return math.sin(2 * math.pi * 1000 * t) + 0.3 * math.sin(2 * math.pi * 3170 * t)

    result = simulate_fixed(BRIDGE, burst, signal_samples + 4800, ticks=16, observe_node=2)
    assert result.final_wave_magnitude <= 4  # LSB


def test_rejects_diodes():
    with pytest.raises(ValueError, match="linear parts only"):
        simulate_fixed(DETECTOR, unit_step, 10, ticks=16, observe_node=2)


def test_rejects_transistors():
    with pytest.raises(ValueError, match="linear parts only"):
        simulate_fixed(CE_AMPLIFIER, unit_step, 10, ticks=16, observe_node=4)


def test_rejects_one_value_per_source():
    with pytest.raises(ValueError, match="one input voltage"):
        simulate_fixed(BRIDGE, lambda n: (0.0,), 2, ticks=1, observe_node=2)
