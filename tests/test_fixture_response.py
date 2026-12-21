"""The CSV files behind the graphs of docs/13 are what the script writes."""

import pytest

from experiments.fixture_response import DOCS_DIR, DUTS, response_csv


@pytest.mark.parametrize("name", DUTS)
def test_committed_response_is_what_the_script_writes(name):
    assert (DOCS_DIR / f"13-response-{name}.csv").read_text() == response_csv(DUTS[name])


def test_series_capacitor_is_3_db_down_at_its_corner():
    rows = response_csv(DUTS["series-c"]).splitlines()

    assert rows[1] == "周波数 (Hz),S21 (dB),S11 (dB)"
    assert rows[7] == "1000,-3.008,-3.012"
