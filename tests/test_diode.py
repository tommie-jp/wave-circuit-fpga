"""The diode's equation over the whole range of its table."""

import math

import pytest

from wavesim.diode import DiodeModel, wright_omega
from wavesim.fixed_sim import FixedFormat, diode_table

# diodes with a sharper knee than the default one, as germanium and Schottky diodes have
SHARP = {
    "leaky": DiodeModel(saturation_current=1e-6, emission=1.1),
    "ideal": DiodeModel(saturation_current=1e-7, emission=1.0),
}


@pytest.mark.parametrize("z", [-800.0, -700.0, -40.0, -39.0, -1.0, 0.5, 2.0, 700.0])
def test_wright_omega_solves_its_equation(z):
    w = wright_omega(z)

    if w == 0.0:  # exp(z) is below the smallest float
        assert z < -700.0
    else:
        assert w + math.log(w) == pytest.approx(z, rel=1e-12, abs=1e-12)


@pytest.mark.parametrize("name", SHARP)
def test_far_in_reverse_the_current_is_the_saturation_current(name):
    model = SHARP[name]

    current = model.current_on_line(-32.0, 1000.0)

    assert current == pytest.approx(-model.saturation_current, rel=1e-9)


@pytest.mark.parametrize("name", SHARP)
def test_a_sharper_diode_has_a_table_too(name):
    table = diode_table(SHARP[name], FixedFormat())

    assert len(table) == 4097
    assert (table[1:] >= table[:-1]).all()
