"""Tick count follows the shape of the circuit, not the number of parts.

The counts depend slightly on the random starting state, hence the tolerances.
"""

from functools import partial

import pytest

from wavesim import convergence
from wavesim.netlist import (
    BRIDGE,
    LC_LOWPASS_5,
    RINGING_BRIDGE,
    TWIN_T,
    rc_ladder,
    resistor_chain,
)

# docs/04 counts the ticks until the node voltages settle, without the states.
ticks_needed = partial(convergence.ticks_needed, include_states=False)


def test_bridges_need_10_and_20_ticks_for_24_bits():
    assert ticks_needed(BRIDGE).for_24_bits == pytest.approx(10, abs=1)
    assert ticks_needed(RINGING_BRIDGE).for_24_bits == pytest.approx(20, abs=2)


def test_lc_lowpass_needs_7_and_twin_t_42_ticks_for_24_bits():
    assert ticks_needed(LC_LOWPASS_5).for_24_bits == pytest.approx(7, abs=1)
    assert ticks_needed(TWIN_T).for_24_bits == pytest.approx(42, abs=3)


@pytest.mark.parametrize("sections", [8, 64])
def test_rc_ladder_does_not_grow_with_length(sections):
    assert ticks_needed(rc_ladder(sections)).for_24_bits == pytest.approx(10, abs=1)


def test_resistor_chain_grows_with_the_square_of_its_length():
    short, long = ticks_needed(resistor_chain(4)), ticks_needed(resistor_chain(16))
    assert short.for_24_bits == pytest.approx(80, rel=0.05)
    assert long.for_24_bits == pytest.approx(950, rel=0.05)
    assert long.rate_per_tick == pytest.approx(0.983, abs=1e-3)


def test_link_resistance_far_from_half_is_slower():
    assert ticks_needed(BRIDGE, link_scale=0.1).for_24_bits > 90


def test_states_of_c_and_l_settle_a_tick_or_two_after_the_node_voltages():
    """What a running simulation needs (the default) against the count of docs/04."""
    for net, nodes_only, with_states in (
        (BRIDGE, 10, 11),
        (RINGING_BRIDGE, 20, 21),
        (LC_LOWPASS_5, 7, 8),
        (TWIN_T, 42, 44),
        (rc_ladder(64), 10, 12),
        (resistor_chain(4), 80, 80),  # no C or L: nothing to wait for
    ):
        assert ticks_needed(net).for_24_bits == nodes_only
        assert convergence.ticks_needed(net).for_24_bits == with_states
