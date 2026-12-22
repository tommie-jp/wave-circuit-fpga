"""Write the response of the single-part fixtures as CSV files for the graphs of docs/13.

Each of the six DUTs of stage 1 (R, C or L, in series and in shunt, Z0 = 50 Ohm) is
driven by a sine at each of the 11 test frequencies in the trapezoid reference (48 kHz).
S21 and S11 are read from the settled response the way a VNA reads them and written,
in dB, to docs/13-response-<name>.csv. The graph fences of the memo draw these as
circles on top of the lines of the ideal part.

Run from the project root:  .venv/bin/python -m experiments.fixture_response
"""

from __future__ import annotations

import math
from pathlib import Path

from wavesim.fixture import Fixture, measure_s_parameters, part, series_fixture, shunt_fixture
from wavesim.reference import simulate_mna

DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"
INPUT_V = 0.5
# Every frequency divides 48 kHz, so one period is a whole number of samples.
FREQUENCIES_HZ = (20, 50, 100, 200, 500, 1000, 2000, 4000, 8000, 12000, 16000)

# name: the fixture; C and L put the corner at 1 kHz (docs/13, section 2.4)
DUTS: dict[str, Fixture] = {
    "series-r": series_fixture(part("R", 50.0)),
    "shunt-r": shunt_fixture(part("R", 50.0)),
    "series-c": series_fixture(part("C", 1.59e-6)),
    "shunt-c": shunt_fixture(part("C", 6.37e-6)),
    "series-l": series_fixture(part("L", 15.9e-3)),
    "shunt-l": shunt_fixture(part("L", 3.98e-3)),
}


def decibels(value: complex) -> float:
    return 20.0 * math.log10(abs(value))


def response_csv(fixture: Fixture) -> str:
    lines = [
        "# computed by experiments/fixture_response.py (trapezoid reference, 48 kHz), not measured",
        "周波数 (Hz),S21 (dB),S11 (dB)",
    ]
    for freq_hz in FREQUENCIES_HZ:
        s21, s11 = measure_s_parameters(fixture, simulate_mna, freq_hz, INPUT_V)
        lines.append(f"{freq_hz},{decibels(s21):.3f},{decibels(s11):.3f}")
    return "\n".join(lines) + "\n"


def main() -> None:
    for name, fixture in DUTS.items():
        path = DOCS_DIR / f"13-response-{name}.csv"
        path.write_text(response_csv(fixture))
        print(f"wrote {path.relative_to(DOCS_DIR.parent)}")


if __name__ == "__main__":
    main()
