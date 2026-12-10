"""Adapted links: a circuit without loops settles after about twice its depth in ticks."""

import numpy as np
import pytest

from wavesim.convergence import ticks_needed
from wavesim.float_sim import WaveNetwork, simulate
from wavesim.links import adapted_links
from wavesim.netlist import (
    BRIDGE,
    DETECTOR,
    LC_LOWPASS_5,
    Part,
    node_count,
    rc_ladder,
    resistor_chain,
)
from wavesim.reference import simulate_mna
from wavesim.signals import sine_plus_step, unit_step
from wavesim.tick_matrix import worst_case_ticks


@pytest.mark.parametrize(("length", "fixed_rule"), [(4, 80), (16, 950)])
def test_resistor_chain_settles_in_its_length_plus_one_ticks(length, fixed_rule):
    net = resistor_chain(length)

    adapted = ticks_needed(net, link_ohm=adapted_links(net, root_node=1)).for_24_bits

    assert adapted == length + 1
    assert ticks_needed(net).for_24_bits == pytest.approx(fixed_rule, rel=0.05)


def test_no_error_survives_twice_the_depth_whatever_the_start():
    net = resistor_chain(16)
    network = WaveNetwork(net, link_ohm=adapted_links(net, root_node=1))

    assert worst_case_ticks(network, tolerance=1e-12) <= 2 * 17 + 1


def test_parts_of_very_different_value_on_one_net_no_longer_slow_it_down():
    divider = (
        Part("Vs", "V", 1, 0, 50.0),
        Part("Ra", "R", 1, 2, 10.0),
        Part("Rb", "R", 2, 0, 1e7),
    )

    adapted = ticks_needed(divider, link_ohm=adapted_links(divider, root_node=1)).for_24_bits

    assert adapted <= 3
    assert ticks_needed(divider).for_24_bits > 150


@pytest.mark.parametrize(
    ("net", "signal", "ticks"),
    [(resistor_chain(16), unit_step, 18), (LC_LOWPASS_5, sine_plus_step, 8)],
    ids=["resistor-chain-16", "lc-lowpass-5"],
)
def test_adapted_links_change_the_speed_but_not_the_answer(net, signal, ticks):
    node = node_count(net)
    links = adapted_links(net, root_node=1)

    wave = simulate(net, signal, 200, ticks=ticks, observe_node=node, link_ohm=links)

    assert np.abs(wave - simulate_mna(net, signal, 200, observe_node=node)).max() < 1e-12


def test_ladders_that_were_already_fast_do_not_get_slower():
    for net in (rc_ladder(8), rc_ladder(64), LC_LOWPASS_5):
        adapted = ticks_needed(net, link_ohm=adapted_links(net, root_node=1)).for_24_bits

        assert adapted <= ticks_needed(net).for_24_bits


def test_pins_on_ground_get_no_link_and_the_root_side_pin_is_matched():
    net = resistor_chain(2)  # Vs 50, R0 1k, R1 1k, RL 1k

    links = adapted_links(net, root_node=1)

    assert links.tolist() == [[50.0, 0.0], [3e3, 2e3], [2e3, 1e3], [1e3, 0.0]]


def test_loops_and_nonlinear_parts_are_refused():
    parallel = (*resistor_chain(2), Part("Rp", "R", 2, 3, 1e3))
    dead_end = (*resistor_chain(1), Part("Rx", "R", 2, 3, 1e3))
    with pytest.raises(ValueError, match="closes a loop"):
        adapted_links(BRIDGE, root_node=1)
    with pytest.raises(ValueError, match="closes a loop"):
        adapted_links(parallel, root_node=1)
    with pytest.raises(ValueError, match="nothing else on it"):
        adapted_links(dead_end, root_node=1)
    with pytest.raises(ValueError, match="linear parts"):
        adapted_links(DETECTOR, root_node=1)
    with pytest.raises(ValueError, match="root_node"):
        adapted_links(resistor_chain(2), root_node=9)


def test_link_ohm_must_be_positive_off_ground_and_fit_the_parts():
    net = resistor_chain(2)
    links = adapted_links(net, root_node=1)
    with pytest.raises(ValueError, match="shape"):
        WaveNetwork(net, link_ohm=links[:2])
    with pytest.raises(ValueError, match="positive"):
        WaveNetwork(net, link_ohm=np.where(links == 3e3, 0.0, links))
