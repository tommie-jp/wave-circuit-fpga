"""Write the LTspice decks of the virtual VNA cases to spice/.

A few representative linear circuits of docs/13 (stages 1 and 3), the single diodes
of stage 4 and the crystal radio of stage 5. experiments/ltspice_export.py runs LTspice
on the decks and saves V(out) as data/ltspice/<name>.csv.

Run from the project root:  .venv/bin/python -m experiments.ltspice_decks
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from wavesim.fixture import Fixture, diode, in_series, part, series_fixture, shunt_fixture
from wavesim.float_sim import InputSignal
from wavesim.ltspice import DEFAULT_MAX_STEP_S, deck
from wavesim.netlist import CRYSTAL_RADIO, DEFAULT_SAMPLE_RATE_HZ, SUPERHET_SAMPLE_RATE_HZ, Netlist
from wavesim.signals import CRYSTAL_RADIO_EXPRESSION, crystal_radio_input, sine, step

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
    sample_rate_hz: float = DEFAULT_SAMPLE_RATE_HZ
    expressions: Mapping[str, str] = field(default_factory=dict)
    grid_s: float | None = None  # save V(out) on this grid instead of at LTspice's own points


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

# The crystal radio: 0.25 ms (the first crest and trough of the 5 kHz envelope) at 20 MHz.
# LTspice gets the input as an expression, like spice/superhet.cir, and may step 2.5 ns at
# most. Its output is saved every 12.5 ns, the step of a reference run at 80 MHz.
CRYSTAL_RADIO_CASE = DeckCase(
    "crystal-radio",
    "crystal radio (docs/13, stage 5): tank, diode, RC load; 594 kHz at 1 V, 5 kHz tone",
    CRYSTAL_RADIO,
    crystal_radio_input,
    5001,
    2,
    max_step_s=2.5e-9,
    sample_rate_hz=SUPERHET_SAMPLE_RATE_HZ,
    expressions={"Vant": CRYSTAL_RADIO_EXPRESSION},
    grid_s=12.5e-9,
)
ALL_CASES = (*CASES, CRYSTAL_RADIO_CASE)


def deck_of(case: DeckCase) -> str:
    return deck(
        case.net,
        case.signal,
        case.samples,
        case.sample_rate_hz,
        case.node,
        case.title,
        case.max_step_s,
        expressions=case.expressions,
    )


def main() -> None:
    for case in ALL_CASES:
        path = SPICE_DIR / f"{case.name}.cir"
        path.write_text(deck_of(case))
        print(f"wrote {path.relative_to(SPICE_DIR.parent)}")


if __name__ == "__main__":
    main()
