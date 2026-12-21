"""LTspice decks are written from the same netlist and input the simulators get.

LTspice solves the analog circuit with a fine step, so the trapezoid reference at 48 kHz
differs from it by the coarseness of the step. Halving the step must divide the
difference by about 4; then the difference is the step, not an error of the netlist.
"""

import numpy as np
import pytest

from experiments.ltspice_decks import CASES, SPICE_DIR, deck_of
from wavesim.ltspice import deck, sample_waveform
from wavesim.netlist import CE_AMPLIFIER, DEFAULT_SAMPLE_RATE_HZ, DETECTOR, Part
from wavesim.reference import simulate_mna
from wavesim.signals import amplifier_inputs, oversampled, unit_step

FS = DEFAULT_SAMPLE_RATE_HZ
FACTORS = (1, 2, 4)  # beyond 4 the 1 us step of LTspice itself shows (about 0.01 mV)
BY_NAME = {case.name: case for case in CASES}
LINEAR_NAMES = [name for name in BY_NAME if "-d-" not in name]

# name: the largest |reference - LTspice| in mV at 48 kHz and at 192 kHz
EXPECTED_MV = {
    "vna-series-c-step": (0.314, 0.022),
    "vna-shunt-l-sine": (0.180, 0.0116),
    "vna-lc-series-sine": (0.398, 0.0245),
}


def test_deck_lists_every_part_and_the_input_as_straight_lines():
    net = (
        Part("Vs", "V", 1, 0, 50.0),
        Part("X1", "L", 1, 2, 1e-3),
        Part("X2", "C", 2, 0, 1e-6),
        Part("RL", "R", 2, 0, 600.0),
    )

    lines = deck(net, unit_step, 3, FS, output_node=2, title="demo").splitlines()

    assert lines == [
        "* demo",
        "VVs Vs_src 0 PWL(0 0 2.08333333e-05 1 4.16666667e-05 1)",
        "RVs Vs_src n1 50",
        "LX1 n1 out 0.001 Rser=0",
        "CX2 out 0 1e-06",
        "RRL out 0 600",
        ".options plotwinsize=0",
        ".tran 0 4.16666667e-05 0 1e-06",
        ".end",
    ]


def test_deck_writes_a_diode_as_the_bare_shockley_equation():
    lines = deck(DETECTOR, unit_step, 3, FS, output_node=2, title="demo").splitlines()

    assert "DD1 n1 out DX" in lines
    assert ".model DX D(Is=1e-09 N=1.8)" in lines
    assert not any(line.startswith(".temp") for line in lines)  # 27 C is LTspice's default


def test_deck_rejects_parts_it_cannot_write_yet():
    with pytest.raises(ValueError, match="R, C, L, D and V only"):
        deck(CE_AMPLIFIER, amplifier_inputs, 3, FS, output_node=4, title="demo")


@pytest.mark.parametrize("name", BY_NAME)
def test_committed_deck_is_what_the_script_writes(name):
    assert (SPICE_DIR / f"{name}.cir").read_text() == deck_of(BY_NAME[name])


def _distance_mv(name: str, factor: int) -> float:
    case = BY_NAME[name]
    rate = FS * factor
    count = (case.samples - 1) * factor + 1
    reference = simulate_mna(
        case.net, oversampled(case.signal, factor), count, case.node, sample_rate_hz=rate
    )
    return 1e3 * float(np.abs(reference - sample_waveform(name, count, rate)).max())


@pytest.mark.parametrize("name", LINEAR_NAMES)
def test_difference_to_ltspice_falls_by_4_when_the_step_is_halved(name):
    distances = [_distance_mv(name, factor) for factor in FACTORS]

    at_48_khz, at_192_khz = EXPECTED_MV[name]
    assert distances[0] == pytest.approx(at_48_khz, rel=0.02)
    assert distances[-1] == pytest.approx(at_192_khz, rel=0.05)
    assert distances[0] / distances[1] == pytest.approx(4.0, abs=0.1)
    assert 3.4 < distances[1] / distances[2] < 4.2


def test_every_source_gets_its_own_input_and_oversampling_keeps_them_apart():
    net = (Part("Va", "V", 1, 0, 50.0), Part("Vb", "V", 2, 0, 1.0), Part("R1", "R", 1, 2, 1e3))

    def two_inputs(n: int) -> tuple[float, float]:
        return 0.1 * n, 9.0

    lines = deck(net, two_inputs, 2, FS, output_node=2, title="demo").splitlines()

    assert lines[1] == "VVa Va_src 0 PWL(0 0 2.08333333e-05 0.1)"
    assert lines[3] == "VVb Vb_src 0 PWL(0 9 2.08333333e-05 9)"
    assert oversampled(two_inputs, 4)(6) == pytest.approx((0.15, 9.0))
    assert oversampled(unit_step, 4)(1) == pytest.approx(0.25)
