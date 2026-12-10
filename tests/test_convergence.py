"""Tick count follows the shape of the circuit, not the number of parts.

The counts depend slightly on the random starting state, hence the tolerances.
"""

import pytest

from wavesim.convergence import ticks_needed
from wavesim.netlist import (
    BRIDGE,
    LC_LOWPASS_5,
    RINGING_BRIDGE,
    TWIN_T,
    rc_ladder,
    resistor_chain,
)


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
