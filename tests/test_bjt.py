"""The transistor part: its currents, their slopes, and the solution on its three lines."""

import pytest

from wavesim.bjt import SC1815_GR, BjtModel

STEP_V = 1e-7
BIAS_POINTS = [(0.6, -3.0), (0.7, -0.5), (0.75, 0.6), (0.3, -8.0), (0.85, -1.0)]


@pytest.mark.parametrize(("vbe", "vbc"), BIAS_POINTS)
def test_slopes_match_numerical_derivatives(vbe, vbc):
    model = SC1815_GR
    cur = model.currents(vbe, vbc)
    up_be, down_be = model.currents(vbe + STEP_V, vbc), model.currents(vbe - STEP_V, vbc)
    up_bc, down_bc = model.currents(vbe, vbc + STEP_V), model.currents(vbe, vbc - STEP_V)

    def numeric(up, down, name):
        return (getattr(up, name) - getattr(down, name)) / (2.0 * STEP_V)

    assert cur.d_base_d_vbe == pytest.approx(numeric(up_be, down_be, "base"), rel=1e-6)
    assert cur.d_collector_d_vbe == pytest.approx(numeric(up_be, down_be, "collector"), rel=1e-6)
    assert cur.d_base_d_vbc == pytest.approx(numeric(up_bc, down_bc, "base"), rel=1e-6, abs=1e-15)
    assert cur.d_collector_d_vbc == pytest.approx(
        numeric(up_bc, down_bc, "collector"), rel=1e-6, abs=1e-15
    )


def test_sc1815_gain_is_300_and_falls_at_high_current():
    small = SC1815_GR.currents(0.6, -5.0)
    large = SC1815_GR.currents(0.85, -5.0)
    assert small.collector / small.base == pytest.approx(300.0 * 1.05, rel=0.01)  # Early: 1 + 5/100
    assert large.collector > 0.1  # 0.1 A and more: above the knee current the gain drops
    assert large.collector / large.base < 200.0


def test_early_voltage_raises_collector_current_with_vce():
    at_1v = SC1815_GR.currents(0.65, 0.65 - 1.0).collector
    at_11v = SC1815_GR.currents(0.65, 0.65 - 11.0).collector
    assert at_11v / at_1v == pytest.approx(1.10, rel=0.01)  # (1 + 11/100) / (1 + 1/100)


def test_defaults_are_ebers_moll():
    cur = BjtModel().currents(0.65, -2.0)
    assert cur.collector / cur.base == pytest.approx(100.0, rel=1e-6)  # the reverse leakage is tiny


@pytest.mark.parametrize(
    ("seen", "resistance"),
    [
        ((1.6, 9.0, 0.0), (500.0, 500.0, 500.0)),  # active
        ((2.0, 0.3, 0.0), (500.0, 500.0, 500.0)),  # saturated
        ((-1.0, 5.0, 0.0), (500.0, 4.7e3, 100.0)),  # cut off
    ],
    ids=["active", "saturated", "cut-off"],
)
def test_solution_satisfies_the_pin_equations(seen, resistance):
    vbe, vbc, cur = SC1815_GR.solve_on_lines(seen, resistance, guess=(0.0, 0.0))
    (s_b, s_c, s_e), (z_b, z_c, z_e) = seen, resistance
    base_v = s_b - z_b * cur.base
    collector_v = s_c - z_c * cur.collector
    emitter_v = s_e + z_e * (cur.base + cur.collector)
    assert vbe == pytest.approx(base_v - emitter_v, abs=1e-9)
    assert vbc == pytest.approx(base_v - collector_v, abs=1e-9)


def test_rejects_non_positive_line_resistance():
    with pytest.raises(ValueError, match="positive"):
        SC1815_GR.solve_on_lines((0.0, 0.0, 0.0), (500.0, 0.0, 500.0), guess=(0.0, 0.0))
