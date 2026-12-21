"""Write the LTspice decks of the virtual VNA cases to spice/.

A few representative linear circuits of docs/13 (stages 1 and 3) and the single diodes
of stage 4. experiments/ltspice_export.py runs LTspice on the decks and saves V(out)
as data/ltspice/<name>.csv.

Run from the project root:  .venv/bin/python -m experiments.ltspice_decks
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from wavesim.fixture import Fixture, diode, in_series, part, series_fixture, shunt_fixture
from wavesim.float_sim import InputSignal
from wavesim.ltspice import DEFAULT_MAX_STEP_S, deck
from wavesim.netlist import DEFAULT_SAMPLE_RATE_HZ, Netlist
from wavesim.signals import sine, step

SPICE_DIR = Path(__file__).resolve().parent.parent / "spice"


@dataclass(frozen=True)
class DeckCase:
    name: str
    title: str
    net: Netlist
    signal: InputSignal
    samples: int
    node: int
    max_step_s: float = DEFAULT_MAX_STEP_S


def _case(name: str, title: str, fixture: Fixture, signal: InputSignal, samples: int) -> DeckCase:
    return DeckCase(name, title, fixture.net, signal, samples, fixture.output_node)


DIODE_MAX_STEP_S = 0.5e-6  # as the diode decks written by hand (spice/detector.cir)
DIODE_SAMPLES = 241  # 5 ms


def _diode_case(arrangement: str, z0: float, volts: float, reverse: bool = False) -> DeckCase:
    """One diode in the fixture, 1 kHz sine. Name: vna-<arrangement>-d-<Z0>-<millivolts>mv[-rev]."""
    build = series_fixture if arrangement == "series" else shunt_fixture
    fixture = build(diode(reverse), z0)
    name = f"vna-{arrangement}-d-{z0:g}-{round(volts * 1000)}mv" + ("-rev" if reverse else "")
    turned = ", reversed" if reverse else ""
    title = (
        f"virtual VNA: {arrangement} diode{turned}, Z0 = {z0:g} ohm, "
        f"{volts:g} V 1 kHz sine sampled at 48 kHz"
    )
    signal = sine(1000.0, volts, DEFAULT_SAMPLE_RATE_HZ)
    return DeckCase(
        name, title, fixture.net, signal, DIODE_SAMPLES, fixture.output_node, DIODE_MAX_STEP_S
    )


_SINE_1_KHZ = "1 kHz sine sampled at 48 kHz"
CASES = (
    _case(
        "vna-series-c-step",
        "virtual VNA: series C 1.59 uF, Z0 = 50 ohm, 0.5 V step in one 48 kHz sample",
        series_fixture(part("C", 1.59e-6)),
        step(0.5),
        145,
    ),
    _case(
        "vna-shunt-l-sine",
        f"virtual VNA: shunt L 3.98 mH, Z0 = 50 ohm, 0.5 V {_SINE_1_KHZ}",
        shunt_fixture(part("L", 3.98e-3)),
        sine(1000.0, 0.5, DEFAULT_SAMPLE_RATE_HZ),
        241,
    ),
    _case(
        "vna-lc-series-sine",
        f"virtual VNA: L 15.9 mH and C 1.59 uF in series, Z0 = 50 ohm, 0.25 V {_SINE_1_KHZ}",
        series_fixture(in_series(part("L", 15.9e-3), part("C", 1.59e-6))),
        sine(1000.0, 0.25, DEFAULT_SAMPLE_RATE_HZ),
        241,
    ),
    _diode_case("series", 50.0, 2.0),
    _diode_case("shunt", 50.0, 2.0),
    _diode_case("series", 1000.0, 2.0),
    _diode_case("shunt", 1000.0, 2.0),
    _diode_case("series", 50.0, 2.0, reverse=True),
    _diode_case("series", 1000.0, 0.5),  # the diode barely turns on: 20 mV comes out
)


def deck_of(case: DeckCase) -> str:
    return deck(
        case.net,
        case.signal,
        case.samples,
        DEFAULT_SAMPLE_RATE_HZ,
        case.node,
        case.title,
        case.max_step_s,
    )


def main() -> None:
    for case in CASES:
        path = SPICE_DIR / f"{case.name}.cir"
        path.write_text(deck_of(case))
        print(f"wrote {path.relative_to(SPICE_DIR.parent)}")


if __name__ == "__main__":
    main()
