"""The Verilog of a circuit computes the same bits as the integer model.

The tests that simulate need iverilog and are skipped without it.
"""

import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from wavesim.fixed_sim import FixedFormat, simulate_fixed
from wavesim.fixture import open_fixture, part, series_fixture, shunt_fixture, through_fixture
from wavesim.netlist import BRIDGE
from wavesim.verilog import verilog_of

RTL = Path(__file__).resolve().parents[1] / "rtl"
SAMPLES = 200
FMT = FixedFormat()

needs_iverilog = pytest.mark.skipif(
    shutil.which("iverilog") is None, reason="iverilog is not installed"
)

# stage 0 (through, open) and stage 1 with one resistor (docs/13)
CIRCUITS = {
    "through": through_fixture(),
    "open": open_fixture(),
    "series 50": series_fixture(part("R", 50.0)),
    "series 1k": series_fixture(part("R", 1e3)),
    "series 1M": series_fixture(part("R", 1e6)),
    "shunt 1": shunt_fixture(part("R", 1.0)),
    "shunt 1k": shunt_fixture(part("R", 1e3)),
}


def source_words(count: int = SAMPLES) -> np.ndarray:
    """Random words over the whole range of a source, the two ends and zero included."""
    top = 1 << (FMT.word_bits - 1)
    random = np.random.default_rng(1).integers(-top, top, count - 3)
    return np.concatenate([[0, top - 1, -top], random])


def model_words(fixture, words: np.ndarray, ticks: int) -> list[int]:
    """What the integer model says, in LSB."""
    one_volt = 1 << FMT.frac_bits
    result = simulate_fixed(
        fixture.net,
        lambda n: words[n] / one_volt,
        len(words),
        ticks=ticks,
        observe_node=fixture.output_node,
        fmt=FMT,
    )
    assert not result.overflowed(FMT), "the Verilog wraps where the model does not"
    return [int(x) for x in np.round(result.output * one_volt)]


def verilog_words(top: str, words: np.ndarray, work: Path) -> list[int]:
    """Simulate ``top`` with the modules of rtl/ and the testbench."""
    (work / "wave_circuit.v").write_text(top, encoding="utf-8")
    (work / "in.txt").write_text("".join(f"{w}\n" for w in words), encoding="ascii")
    sources = [RTL / "wave_part.v", RTL / "wave_net.v", RTL / "wave_tb.v", work / "wave_circuit.v"]
    built = subprocess.run(
        ["iverilog", "-g2012", "-Wall", "-o", str(work / "sim"), *map(str, sources)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert built.returncode == 0 and built.stderr == "", built.stderr
    ran = subprocess.run(
        ["vvp", "-N", str(work / "sim"), f"+in={work / 'in.txt'}", f"+out={work / 'out.txt'}"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert ran.returncode == 0, ran.stdout + ran.stderr
    return [int(line) for line in (work / "out.txt").read_text(encoding="ascii").split()]


@needs_iverilog
@pytest.mark.parametrize("ticks", [1, 2, 5])
@pytest.mark.parametrize("name", CIRCUITS)
def test_verilog_matches_the_integer_model_bit_for_bit(name, ticks, tmp_path):
    fixture, words = CIRCUITS[name], source_words()
    top = verilog_of(fixture.net, fixture.output_node, ticks)

    assert verilog_words(top, words, tmp_path) == model_words(fixture, words, ticks)


@needs_iverilog
def test_a_coefficient_off_by_one_is_caught(tmp_path):
    fixture, words = CIRCUITS["series 1k"], source_words()
    top = verilog_of(fixture.net, fixture.output_node, ticks=2)
    broken = re.sub(r"18'd(\d+)", lambda m: f"18'd{int(m[1]) + 1}", top, count=1)

    assert broken != top
    assert verilog_words(broken, words, tmp_path) != model_words(fixture, words, ticks=2)


@pytest.mark.parametrize(
    "net",
    [series_fixture(part("C", 1e-6)).net, shunt_fixture(part("L", 1e-3)).net, BRIDGE],
    ids=["capacitor", "inductor", "bridge"],
)
def test_parts_that_are_not_written_yet_are_refused(net):
    with pytest.raises(ValueError, match="only voltage sources and resistors"):
        verilog_of(net, observe_node=1, ticks=2)


@pytest.mark.parametrize(
    ("observe_node", "ticks", "fmt", "message"),
    [
        (0, 2, FMT, "observe_node"),
        (3, 2, FMT, "observe_node"),
        (2, 0, FMT, "ticks"),
        (2, 2, FixedFormat(rounding="floor"), "rounding"),
        (2, 2, FixedFormat(net_form="difference"), "net_form"),
    ],
)
def test_settings_the_verilog_cannot_follow_are_refused(observe_node, ticks, fmt, message):
    with pytest.raises(ValueError, match=message):
        verilog_of(CIRCUITS["series 1k"].net, observe_node, ticks, fmt)
