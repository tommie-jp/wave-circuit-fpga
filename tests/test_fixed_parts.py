"""Two things the integer model does beyond the plain parts: capacitors with no pin on
ground get wider links (docs/13, "fix A"), and diodes look their answer up in a table.

The integer model is compared with the floating-point one on the same links and with
enough ticks; what is left is rounding and the straight lines of the diode table.
"""

import math

import numpy as np
import pytest

from experiments.ltspice_decks import CASES
from wavesim.convergence import ticks_needed
from wavesim.diode import DiodeModel
from wavesim.fixed_sim import FixedFormat, diode_table, net_differences, simulate_fixed
from wavesim.fixture import in_series, part, series_fixture
from wavesim.float_sim import WaveNetwork, simulate
from wavesim.links import part_links
from wavesim.netlist import (
    CLIPPER,
    DEFAULT_SAMPLE_RATE_HZ,
    DETECTOR,
    DOUBLER,
    RC_LADDER_3,
    RINGING_BRIDGE,
    TWIN_T,
)
from wavesim.reference import simulate_mna
from wavesim.signals import detector_sine, sine, sine_plus_step, step

FS = DEFAULT_SAMPLE_RATE_HZ
LSB_V = 2.0**-20
PLAIN = FixedFormat()
FIX_A = FixedFormat(capacitor_link_shift=2)  # links of 3.5 times the port resistance

# --- Capacitors with no pin on ground -------------------------------------------------

_SERIES_C = series_fixture(part("C", 1.59e-6))
_SERIES_C_X2 = series_fixture(in_series(part("C", 3.18e-6), part("C", 3.18e-6)))
_LC_SERIES = series_fixture(in_series(part("L", 15.9e-3), part("C", 1.59e-6)))
# name: (netlist, input, output node, ticks for 24 bits plain and with fix A,
#        distance to the reference at 32 ticks in LSB, plain and with fix A)
UNGROUNDED = {
    "series C": (_SERIES_C.net, step(0.5), 2, (131, 35), (5452, 4.0)),
    "series C x2": (_SERIES_C_X2.net, step(0.5), 2, (471, 77), (94972, 425)),
    "LC in series": (_LC_SERIES.net, sine(1000.0, 0.25, FS), 2, (244, 55), (1804, 11.5)),
    "twin-t": (TWIN_T, step(0.5), 4, (44, 41), (25.1, 9.0)),
}


def _links(net, fmt: FixedFormat) -> np.ndarray:
    return part_links(net, FS, fmt.capacitor_link_scale)


@pytest.mark.parametrize("name", UNGROUNDED)
def test_fix_a_cuts_the_ticks_of_ungrounded_capacitors(name):
    net, _, _, (plain, fixed), _ = UNGROUNDED[name]

    assert ticks_needed(net, link_ohm=_links(net, PLAIN)).for_24_bits == plain
    assert ticks_needed(net, link_ohm=_links(net, FIX_A)).for_24_bits == fixed


@pytest.mark.parametrize("name", UNGROUNDED)
def test_fix_a_brings_the_integer_model_close_to_the_reference_at_32_ticks(name):
    net, signal, node, _, (plain_lsb, fixed_lsb) = UNGROUNDED[name]
    reference = simulate_mna(net, signal, 200, node)

    def distance_lsb(fmt: FixedFormat) -> float:
        output = simulate_fixed(net, signal, 200, ticks=32, observe_node=node, fmt=fmt).output
        return float(np.abs(output - reference).max()) / LSB_V

    assert distance_lsb(PLAIN) == pytest.approx(plain_lsb, rel=0.02)
    assert distance_lsb(FIX_A) == pytest.approx(fixed_lsb, rel=0.05, abs=0.5)


@pytest.mark.parametrize("name", UNGROUNDED)
def test_integer_model_with_fix_a_matches_the_wave_simulator_on_the_same_links(name):
    net, signal, node, (_, needed), _ = UNGROUNDED[name]
    ticks = max(32, needed)

    fixed = simulate_fixed(net, signal, 200, ticks=ticks, observe_node=node, fmt=FIX_A)

    wave = simulate(net, signal, 200, ticks=ticks, observe_node=node, link_ohm=_links(net, FIX_A))
    assert np.abs(fixed.output - wave).max() < 16 * LSB_V  # 9.1 LSB at most (twin-T)
    assert not fixed.overflowed(FIX_A)


def test_fix_a_leaves_capacitors_on_ground_alone():
    args = (RC_LADDER_3, step(0.5), 100)

    plain = simulate_fixed(*args, ticks=16, observe_node=4, fmt=PLAIN).output
    fixed = simulate_fixed(*args, ticks=16, observe_node=4, fmt=FIX_A).output

    assert (plain == fixed).all()


def test_the_integer_model_runs_at_other_sample_rates():
    args = (RC_LADDER_3, step(0.5), 201)

    fixed = simulate_fixed(*args, ticks=16, observe_node=4, sample_rate_hz=4 * FS)

    wave = simulate(*args, ticks=16, observe_node=4, sample_rate_hz=4 * FS)
    # 98 LSB, against 46 LSB at 48 kHz: at a finer step a capacitor changes by less per
    # sample, and the rounding of every sample adds up in its state (see the test below)
    assert np.abs(fixed.output - wave).max() < 128 * LSB_V
    # sample 200 at 192 kHz and sample 50 at 48 kHz are the same instant
    at_48_khz = simulate_fixed(RC_LADDER_3, step(0.5), 51, ticks=16, observe_node=4).output[50]
    assert fixed.output[200] == pytest.approx(at_48_khz, abs=2e-3)


# --- Diodes ---------------------------------------------------------------------------

# name: (netlist, input, samples, output node, ticks enough for the waves to settle)
DIODES = {
    **{
        case.name: (case.net, case.signal, case.samples, case.node, 128)
        for case in CASES
        if "-d-" in case.name
    },
    "detector": (DETECTOR, detector_sine, 241, 2, 64),
    "clipper": (CLIPPER, detector_sine, 241, 2, 64),
}


def test_diode_table_holds_link_resistance_times_current():
    table = diode_table(DiodeModel(), PLAIN)

    assert table.size == 4097  # -32 V to +32 V in steps of 15.6 mV
    assert table[2048] == 0  # nothing flows at 0 V
    assert (np.diff(table) >= 0).all()
    assert table[0] == -1  # the reverse current, 500 Ohm x 1 nA = 0.5 LSB, rounds to 1 LSB
    # far above the knee the diode is almost a short: about half of what it sees
    assert table[-1] * LSB_V == pytest.approx(16.0, abs=0.5)


@pytest.mark.parametrize("name", DIODES)
@pytest.mark.parametrize(("step_bits", "limit_mv"), [(14, 0.1), (12, 0.05)])
def test_diode_circuits_match_the_wave_simulator(name, step_bits, limit_mv):
    """15.6 mV steps: 0.073 mV at most. 3.9 mV steps: 0.035 mV at most (rounding is left)."""
    net, signal, samples, node, ticks = DIODES[name]
    fmt = FixedFormat(diode_step_bits=step_bits)

    fixed = simulate_fixed(net, signal, samples, ticks=ticks, observe_node=node, fmt=fmt)

    wave = simulate(net, signal, samples, ticks=ticks, observe_node=node)
    assert 1e3 * np.abs(fixed.output - wave).max() < limit_mv
    assert not fixed.overflowed(fmt)
    assert not fixed.diode_left_the_table(fmt)


def test_a_diode_sees_more_than_the_24_bit_word_while_the_waves_fit():
    net, signal, samples, node, ticks = DIODES["vna-series-d-50-2000mv"]

    fixed = simulate_fixed(net, signal, samples, ticks=ticks, observe_node=node)

    assert fixed.bits_used == pytest.approx(22.9, abs=0.1)  # waves and states
    assert math.log2(fixed.diode_seen_magnitude) + 1.0 == pytest.approx(24.7, abs=0.1)


def test_a_table_as_narrow_as_the_word_gives_a_wrong_answer_and_says_so():
    net, signal, samples, node, ticks = DIODES["vna-series-d-50-2000mv"]
    narrow = FixedFormat(diode_seen_bits=24)  # the table ends at +-8 V

    fixed = simulate_fixed(net, signal, samples, ticks=ticks, observe_node=node, fmt=narrow)

    assert fixed.diode_left_the_table(narrow)
    assert np.abs(fixed.output - simulate_mna(net, signal, samples, node)).max() > 0.1


def test_the_doubler_needs_more_than_17_coefficient_bits():
    """A 47 kOhm load on a net of 5 Ohm links has a weight of 0.00046: 17 bits bend it by 1 %."""
    args = (DOUBLER, detector_sine, 241)
    wave = simulate(*args, ticks=128, observe_node=3, link_ohm=_links(DOUBLER, FIX_A))

    def distance_mv(coef_bits: int) -> float:
        fmt = FixedFormat(capacitor_link_shift=2, coef_bits=coef_bits)
        fixed = simulate_fixed(*args, ticks=128, observe_node=3, fmt=fmt)
        return 1e3 * float(np.abs(fixed.output - wave).max())

    assert distance_mv(17) == pytest.approx(1.05, rel=0.1)
    assert distance_mv(23) < 0.1


@pytest.mark.parametrize(
    "options",
    [{"capacitor_link_shift": 5}, {"diode_step_bits": 0}, {"diode_seen_bits": 15}],
)
def test_format_rejects_values_the_model_cannot_use(options):
    with pytest.raises(ValueError, match="need 0"):
        FixedFormat(**options)


# --- The difference form of a net (experiments/coefficient_bits.py) -------------------

DIFFERENCE = {"net_form": "difference"}


def _distance_lsb(net, signal, samples, node, ticks, options, sample_rate_hz=FS) -> float:
    """Integer model against the wave simulator on the same links, in LSB of 2**-20 V."""
    fmt = FixedFormat(**options)
    links = part_links(net, sample_rate_hz, fmt.capacitor_link_scale)
    args = (net, signal, samples, ticks, node)
    wave = simulate(*args, sample_rate_hz=sample_rate_hz, link_ohm=links)
    fixed = simulate_fixed(*args, fmt=fmt, sample_rate_hz=sample_rate_hz)
    return float(np.abs(fixed.output - wave).max()) / LSB_V


def test_difference_form_stores_every_weight_with_all_17_bits():
    network = WaveNetwork(DOUBLER, link_ohm=_links(DOUBLER, FIX_A))

    differences = net_differences(network, 17)

    used = differences.mantissa[differences.mantissa > 0]
    assert ((used >= 1 << 16) & (used <= 1 << 17)).all()  # the top bit is set
    assert differences.shift.max() == 28  # the weight of 0.00046: 11 bits further down
    # one pin of every net is the reference and has no weight of its own
    for node in (1, 2, 3):
        on_net = network.nodes.ravel() == node
        assert (differences.mantissa[on_net] == 0).sum() == 1


@pytest.mark.parametrize(
    ("net", "signal", "node", "ticks", "options", "sum_lsb", "difference_lsb"),
    [
        (DOUBLER, detector_sine, 3, 128, {"capacitor_link_shift": 2}, 1107, 73),
        (RINGING_BRIDGE, sine_plus_step, 3, 32, {}, 428, 17),
        (TWIN_T, sine_plus_step, 4, 64, {}, 34, 12),
    ],
    ids=["doubler", "ringing-bridge", "twin-t"],
)
def test_difference_form_mends_small_weights_without_more_bits(
    net, signal, node, ticks, options, sum_lsb, difference_lsb
):
    """17 bits in the difference form are as good as 23 bits in the sum form."""
    args = (net, signal, 400 if net is not DOUBLER else 241, node, ticks)

    assert _distance_lsb(*args, options) == pytest.approx(sum_lsb, rel=0.05)
    assert _distance_lsb(*args, {**options, **DIFFERENCE}) == pytest.approx(
        difference_lsb, rel=0.1, abs=1.0
    )


def test_a_finer_step_needs_more_fraction_bits_and_the_difference_form():
    """RC ladder at 192 kHz: 134 LSB as it is, 9.5 LSB with 24 fraction bits and differences."""
    args = (RC_LADDER_3, sine_plus_step, 1600, 4, 32)
    wide = {"word_bits": 28, "frac_bits": 24, **DIFFERENCE}

    assert _distance_lsb(*args, {}, 4 * FS) == pytest.approx(134, rel=0.05)
    assert _distance_lsb(*args, {"coef_bits": 23}, 4 * FS) > 120  # more coefficient bits: no help
    assert _distance_lsb(*args, wide, 4 * FS) < 16


def test_format_rejects_an_unknown_net_form():
    with pytest.raises(ValueError, match="unknown net_form"):
        FixedFormat(net_form="product")
