"""Per-kind part rules: the plain rule changes nothing, the tuned rules need fewer ticks."""

import numpy as np
import pytest

from wavesim.float_sim import TUNED_PART_RULES, PartRule, simulate
from wavesim.netlist import BRIDGE, CE_AMPLIFIER, DETECTOR
from wavesim.signals import amplifier_inputs, detector_sine, sine_plus_step

SAMPLES = 600
SKIP = 200  # the first samples, while the supply and the coupling capacitors settle
SETTLED_TICKS = 200  # the answer both runs are compared with


def _relative_error(net, signal, node, ticks, rules):
    settled = simulate(net, signal, SAMPLES, SETTLED_TICKS, node)
    wave = simulate(net, signal, SAMPLES, ticks, node, part_rules=rules)
    return np.abs(wave[SKIP:] - settled[SKIP:]).max() / np.ptp(settled[SKIP:])


def test_plain_rules_give_the_plain_update():
    plain = simulate(BRIDGE, sine_plus_step, SAMPLES, ticks=8, observe_node=2)
    ruled = simulate(BRIDGE, sine_plus_step, SAMPLES, ticks=8, observe_node=2, part_rules={})
    assert np.abs(plain - ruled).max() < 1e-12


@pytest.mark.parametrize(
    ("net", "signal", "node", "ticks"),
    [(CE_AMPLIFIER, amplifier_inputs, 4, 20), (DETECTOR, detector_sine, 2, 10)],
)
def test_tuned_rules_reach_0_1_percent_with_fewer_ticks(net, signal, node, ticks):
    assert _relative_error(net, signal, node, ticks, None) > 1e-3
    assert _relative_error(net, signal, node, ticks, TUNED_PART_RULES) < 1e-3


def test_rejects_rule_out_of_range():
    with pytest.raises(ValueError):
        PartRule(relax=2.5)
    with pytest.raises(ValueError):
        PartRule(momentum=1.0)


def test_rejects_unknown_kind():
    with pytest.raises(ValueError):
        simulate(BRIDGE, sine_plus_step, 4, 4, 2, part_rules={"X": PartRule()})
