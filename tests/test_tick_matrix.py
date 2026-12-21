"""One tick never amplifies, and the only waves that do not die out are hidden (docs/07)."""

import numpy as np
import pytest

from wavesim.convergence import ticks_needed
from wavesim.float_sim import WaveNetwork, Waves
from wavesim.netlist import (
    BRIDGE,
    DETECTOR,
    LC_LOWPASS_5,
    RINGING_BRIDGE,
    TWIN_T,
    node_count,
    rc_ladder,
    resistor_chain,
)
from wavesim.tick_matrix import tick_matrix, tick_spectrum, worst_case_ticks

LINEAR = [BRIDGE, RINGING_BRIDGE, LC_LOWPASS_5, TWIN_T, rc_ladder(8), resistor_chain(4)]
IDS = ["bridge", "ringing-bridge", "lc-lowpass-5", "twin-t", "rc-ladder-8", "resistor-chain-4"]


@pytest.mark.parametrize("net", LINEAR, ids=IDS)
@pytest.mark.parametrize("link_scale", [0.1, 0.5, 2.0])
def test_one_tick_never_grows_the_wave_power(net, link_scale):
    spectrum = tick_spectrum(WaveNetwork(net, link_scale=link_scale))

    assert spectrum.power_gain == pytest.approx(1.0, abs=1e-12)


@pytest.mark.parametrize("net", LINEAR, ids=IDS)
@pytest.mark.parametrize("link_scale", [0.1, 0.5, 2.0])
def test_waves_that_never_die_number_parts_minus_nets_and_the_rest_shrink(net, link_scale):
    network = WaveNetwork(net, link_scale=link_scale)

    spectrum = tick_spectrum(network)

    assert spectrum.hidden_modes == network.part_count - node_count(net)
    assert spectrum.visible_rate < 1.0


def test_hidden_waves_flip_sign_and_leave_every_net_at_zero_volts():
    network = WaveNetwork(BRIDGE)
    matrix = tick_matrix(network)
    _, singular, rows = np.linalg.svd(matrix + np.eye(len(matrix)))
    hidden = rows[singular < 1e-9] * np.sqrt(network.link_r.ravel())  # back to volts
    no_sources = np.zeros(network.part_count)

    assert len(hidden) == network.part_count - node_count(BRIDGE)
    for wave in hidden:
        result = network.tick(Waves(wave.reshape(-1, 2), np.zeros((0, 3))), no_sources)

        assert np.allclose(result.waves.parts.ravel(), -wave, atol=1e-12)
        assert np.abs(result.node_voltages).max() < 1e-12
        assert np.abs(result.currents).max() < 1e-15


@pytest.mark.parametrize("net", LINEAR, ids=IDS)
def test_visible_rate_is_the_measured_rate_per_tick(net):
    predicted = tick_spectrum(WaveNetwork(net)).visible_rate

    measured = ticks_needed(net).rate_per_tick

    assert measured == pytest.approx(predicted, abs=0.01)


@pytest.mark.parametrize(
    ("net", "expected"),
    [(BRIDGE, 10), (TWIN_T, 41), (resistor_chain(16), 976)],
    ids=["bridge", "twin-t", "resistor-chain-16"],
)
def test_worst_case_ticks_are_close_above_the_measured_ticks(net, expected):
    worst = worst_case_ticks(WaveNetwork(net))

    assert worst == pytest.approx(expected, rel=0.03, abs=1)
    # the measured count starts from one random state, so it may exceed the bound by a tick or two
    assert ticks_needed(net, include_states=False).for_24_bits <= worst + 2


def test_tick_matrix_rejects_nonlinear_parts():
    with pytest.raises(ValueError, match="linear parts"):
        tick_matrix(WaveNetwork(DETECTOR))
