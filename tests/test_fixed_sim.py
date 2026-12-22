"""The integer model stays close to the floating-point one and does not drift."""

import math

import numpy as np
import pytest

from wavesim.fixed_sim import FixedFormat, net_coefficients, simulate_fixed
from wavesim.fixture import part, series_fixture, shunt_fixture
from wavesim.float_sim import WaveNetwork, simulate
from wavesim.netlist import (
    BRIDGE,
    DEFAULT_SAMPLE_RATE_HZ,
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
        assert coefs[network.nodes.ravel() == node].sum() == 1 << 17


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


def test_rejects_more_inputs_than_sources():
    with pytest.raises(ValueError, match="2 voltages for 1 voltage sources"):
        simulate_fixed(BRIDGE, lambda n: (0.0, 1.0), 2, ticks=1, observe_node=2)


def test_waves_and_states_are_measured_apart():
    # a series inductor with its corner at 1 kHz: 1 V moves its state by about 15 V
    fixture = series_fixture(part("L", 15.9e-3))
    fmt = FixedFormat()
    result = simulate_fixed(
        fixture.net, unit_step, 200, ticks=16, observe_node=fixture.output_node, fmt=fmt
    )

    assert result.wave_magnitude < 1 << 23 <= result.state_magnitude
    assert result.wave_magnitude >= result.final_wave_magnitude
    assert result.overflowed(fmt)  # something is wider than the word ...
    assert result.fits_registers(fmt)  # ... but only a state, whose register is wider
    assert not result.fits_registers(FixedFormat(state_extra_bits=0))


@pytest.mark.parametrize("extra", [-1, 3])
def test_state_register_is_at_most_two_bits_wider_than_a_wave(extra):
    with pytest.raises(ValueError, match="state_extra_bits"):
        FixedFormat(state_extra_bits=extra)


@pytest.mark.parametrize(
    ("volts", "fits"), [(7.9, True), (-8.0, True), (8.0, False), (-8.5, False)]
)
def test_a_source_beyond_its_word_does_not_fit(volts, fits):
    # the waves stay small, but a 24-bit source port cannot carry +8 V or more
    fixture = shunt_fixture(part("R", 1.0))
    fmt = FixedFormat()
    result = simulate_fixed(
        fixture.net, lambda n: volts, 20, ticks=3, observe_node=fixture.output_node, fmt=fmt
    )

    assert result.wave_magnitude < 1 << 23
    assert result.fits_registers(fmt) is fits
