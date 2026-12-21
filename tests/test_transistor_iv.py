"""Stage 6 of docs/13: the characteristic curves of the 2SC1815-GR model against LTspice.

The simulators compute the transistor with wavesim/bjt.py. Its output characteristics
and Gummel plot are compared with LTspice's DC sweeps of the same model card
(data/ltspice/q-iv-*.csv, written by experiments/transistor_iv.py through LTspice).
"""

import pytest

from experiments.transistor_iv import (
    BASE_CURRENTS_UA,
    DECKS,
    GUMMEL_VCE_V,
    SPICE_DIR,
    collector_current_at_base_current,
    gummel_curves,
    output_curves,
    read_gummel_data,
    read_output_data,
)
from wavesim.bjt import SC1815_GR


@pytest.mark.parametrize("name", sorted(DECKS))
def test_committed_iv_deck_is_what_the_script_writes(name):
    assert (SPICE_DIR / f"{name}.cir").read_text() == DECKS[name]()


def test_output_characteristics_match_ltspice_within_10_na():
    ltspice = read_output_data()
    model = output_curves()

    assert sorted(ltspice) == list(BASE_CURRENTS_UA)
    worst_a = 0.0
    for ua in BASE_CURRENTS_UA:
        assert len(ltspice[ua]) == len(model[ua])
        for (vce, ic_a), (vce_model, ic_ma) in zip(ltspice[ua], model[ua], strict=True):
            assert vce == pytest.approx(vce_model, abs=1e-9)
            worst_a = max(worst_a, abs(ic_a - 1e-3 * ic_ma))
    assert worst_a < 10e-9  # 3 nA when written


def test_gummel_plot_matches_ltspice_within_a_thousandth():
    ltspice = read_gummel_data()
    model = gummel_curves()

    assert len(ltspice) == len(model)
    for (vbe, ib, ic), (vbe_model, ib_model, ic_model) in zip(ltspice, model, strict=True):
        assert vbe == pytest.approx(vbe_model, abs=1e-9)
        assert ib == pytest.approx(ib_model, rel=1e-3)  # 1.3e-4 when written
        assert ic == pytest.approx(ic_model, rel=1e-3)


def test_small_current_gain_is_bf_raised_by_the_early_voltage():
    vbe, ib, ic = gummel_curves()[0]  # 11 nA of collector current: the knee does not act
    vbc = vbe - GUMMEL_VCE_V

    expected = SC1815_GR.forward_beta * (1.0 - vbc / SC1815_GR.forward_early_v)
    assert ic / ib == pytest.approx(expected, rel=1e-4)  # 313


def test_current_gain_falls_at_the_knee_current():
    _, ib, ic = gummel_curves()[-1]  # 200 mA, the knee current IKF

    assert ic == pytest.approx(SC1815_GR.forward_knee_current, rel=0.05)
    assert ic / ib < 0.6 * SC1815_GR.forward_beta


def test_collector_current_rises_with_vce_by_the_early_voltage():
    ib = 10e-6
    at_5 = collector_current_at_base_current(SC1815_GR, ib, 5.0)
    at_10 = collector_current_at_base_current(SC1815_GR, ib, 10.0)

    # Ic = BF Ib (1 - vbc / VAF), and vbc falls by 5 V while vbe barely moves
    assert at_10 / at_5 - 1.0 == pytest.approx(5.0 / SC1815_GR.forward_early_v / 1.05, rel=0.02)
