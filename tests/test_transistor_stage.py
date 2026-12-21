"""Stage 6 of docs/13: one transistor, as an emitter follower and as a common emitter.

Neither circuit has a capacitor or an inductor, so the trapezoidal rule adds no error
and the reference agrees with LTspice to its tolerance. What is left to check is how
many ticks the wave simulator needs. The integer model does not handle transistors yet.
"""

import numpy as np
import pytest

from experiments.ltspice_decks import TRANSISTOR_CASES, deck_of
from wavesim.float_sim import WaveNetwork, simulate
from wavesim.ltspice import deck, sample_waveform
from wavesim.netlist import COMMON_EMITTER, DEFAULT_SAMPLE_RATE_HZ, EMITTER_FOLLOWER, Transistor
from wavesim.reference import simulate_mna
from wavesim.signals import transistor_inputs

FS = DEFAULT_SAMPLE_RATE_HZ
SAMPLES = 241  # the 5 ms of the triangle
CASES = {case.name: case for case in TRANSISTOR_CASES}
MATCHED = {"match_transistor_links": True}


def _reference(net, node: int = 3) -> np.ndarray:
    return simulate_mna(net, transistor_inputs, SAMPLES, node)


def _distance_mv(net, ticks: int, options: dict) -> float:
    wave = simulate(net, transistor_inputs, SAMPLES, ticks=ticks, observe_node=3, **options)
    return 1e3 * float(np.abs(wave - _reference(net)).max())


def test_deck_writes_the_transistor_and_its_model():
    lines = deck_of(CASES["q-common-emitter"]).splitlines()

    assert "QQ1 out n1 0 QX" in lines  # collector, base, emitter
    assert ".model QX NPN(Is=2.04e-15 Bf=300 Br=3.377 Vaf=100 Ikf=0.2)" in lines


def test_deck_rejects_two_transistor_models_in_one_circuit():
    other = Transistor("Q2", collector=2, base=1, emitter=0)  # the default model
    with pytest.raises(ValueError, match="one transistor model"):
        deck((*COMMON_EMITTER, other), transistor_inputs, 3, FS, 3, "demo")


def test_the_follower_follows_and_the_common_emitter_saturates():
    follower, common = _reference(EMITTER_FOLLOWER), _reference(COMMON_EMITTER)

    assert follower.max() == pytest.approx(1.260, abs=0.002)  # 2 V in: one junction lower
    assert common.max() == pytest.approx(9.0, abs=0.001)  # cut off: the supply
    assert common.min() < 0.1  # saturated: the collector sits on the emitter


# --- Comparison 1: LTspice <-> simulate_mna -------------------------------------------


@pytest.mark.parametrize(
    ("name", "limit_v"),
    [("q-emitter-follower", 2e-6), ("q-common-emitter", 2e-4)],
)
def test_reference_and_ltspice_agree(name, limit_v):
    """0.7 uV for the follower. 66 uV for the common emitter, whose collector falls 9 V
    within 0.1 V of input: that is inside LTspice's own tolerance (reltol 0.001)."""
    case = CASES[name]

    reference = simulate_mna(case.net, case.signal, case.samples, case.node)

    assert np.abs(reference - sample_waveform(name, case.samples, FS)).max() < limit_v


# --- Comparison 2: simulate_mna <-> wave simulator ------------------------------------


def test_follower_settles_with_the_fixed_links_and_faster_with_matched_ones():
    assert _distance_mv(EMITTER_FOLLOWER, 32, {}) == pytest.approx(0.78, rel=0.1)
    assert _distance_mv(EMITTER_FOLLOWER, 64, {}) == pytest.approx(0.032, rel=0.1)
    assert _distance_mv(EMITTER_FOLLOWER, 32, MATCHED) == pytest.approx(0.0018, rel=0.1)


def test_common_emitter_never_settles_with_500_ohm_links():
    """Volts off whatever the ticks: the saturated collector faces a 1 Ohm supply (docs/06)."""
    assert _distance_mv(COMMON_EMITTER, 32, {}) > 7000.0
    assert _distance_mv(COMMON_EMITTER, 128, {}) > 7000.0


def test_common_emitter_with_matched_links_needs_256_ticks():
    assert _distance_mv(COMMON_EMITTER, 64, MATCHED) == pytest.approx(439.0, rel=0.1)
    assert _distance_mv(COMMON_EMITTER, 256, MATCHED) == pytest.approx(4.5, rel=0.1)


def test_the_slow_part_is_the_steep_fall_of_the_collector_not_the_saturated_floor():
    """With matched links at 64 ticks: 0.44 V off while the collector falls, 0.1 mV off once
    it is saturated. The gain is highest in between, and so is the number of ticks needed."""
    wave = simulate(COMMON_EMITTER, transistor_inputs, SAMPLES, ticks=64, observe_node=3, **MATCHED)
    reference = _reference(COMMON_EMITTER)
    error = np.abs(wave - reference)
    saturated = reference < 0.5

    assert error[saturated].max() < 1e-3
    assert error[~saturated].max() == pytest.approx(0.439, rel=0.1)


# --- The link of an emitter on ground (experiments/common_emitter_ticks.py) -----------

EMITTER_100 = {**MATCHED, "grounded_emitter_ohm": 100.0}


def test_matched_rule_gives_the_grounded_emitter_a_link_far_from_what_it_looks_like():
    matched = WaveNetwork(COMMON_EMITTER, **MATCHED).q_link_r[0]
    mended = WaveNetwork(COMMON_EMITTER, **EMITTER_100).q_link_r[0]

    assert matched == pytest.approx([10e3, 4.7e3, 4.7e3])  # base, collector, emitter
    assert mended == pytest.approx([10e3, 4.7e3, 10e3 / 300.0 + 100.0])


def test_a_100_ohm_emitter_link_brings_the_common_emitter_to_32_ticks():
    """1.2 V off at 32 ticks with the matched rule, 0.19 mV with the emitter's link mended."""
    assert _distance_mv(COMMON_EMITTER, 32, MATCHED) == pytest.approx(1224.0, rel=0.1)
    assert _distance_mv(COMMON_EMITTER, 16, EMITTER_100) == pytest.approx(0.23, rel=0.15)
    assert _distance_mv(COMMON_EMITTER, 32, EMITTER_100) == pytest.approx(0.19, rel=0.15)


def test_the_emitter_option_leaves_a_circuit_without_a_grounded_emitter_alone():
    plain = WaveNetwork(EMITTER_FOLLOWER, **MATCHED).q_link_r
    mended = WaveNetwork(EMITTER_FOLLOWER, **EMITTER_100).q_link_r

    assert (plain == mended).all()


def test_the_emitter_option_needs_matched_links():
    with pytest.raises(ValueError, match="needs match_transistor_links"):
        WaveNetwork(COMMON_EMITTER, grounded_emitter_ohm=100.0)
