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
from wavesim.netlist import (
    BRIDGE,
    COMMON_EMITTER,
    DEFAULT_SAMPLE_RATE_HZ,
    DETECTOR,
    LC_LOWPASS_5,
    RC_LADDER_3,
    RESISTOR_CHAIN_4,
    RINGING_BRIDGE,
    TWIN_T,
    Part,
    node_count,
)
from wavesim.verilog import verilog_of

RTL = Path(__file__).resolve().parents[1] / "rtl"
SAMPLES = 200
HOLD = 40  # samples a level of the square wave lasts: long enough for a state to build up
FMT = FixedFormat()
ONE_VOLT = 1 << FMT.frac_bits
FULL_SCALE_V = 8.0  # the whole range of a source
SIGNAL_V = 0.5  # with capacitors and inductors: a 1 V step keeps the waves in their word

needs_iverilog = pytest.mark.skipif(
    shutil.which("iverilog") is None, reason="iverilog is not installed"
)


def _of(fixture):
    return fixture.net, fixture.output_node


# stage 0 (through, open) and stage 1 with one resistor (docs/13): (net, observed node)
RESISTIVE = {
    "through": _of(through_fixture()),
    "open": _of(open_fixture()),
    "series R 50": _of(series_fixture(part("R", 50.0))),
    "series R 1k": _of(series_fixture(part("R", 1e3))),
    "series R 1M": _of(series_fixture(part("R", 1e6))),
    "shunt R 1": _of(shunt_fixture(part("R", 1.0))),
    "shunt R 1k": _of(shunt_fixture(part("R", 1e3))),
}

# one capacitor or inductor with its corner at 1 kHz, and the linear circuits of the memos
REACTIVE = {
    "series C": _of(series_fixture(part("C", 1.59e-6))),
    "shunt C": _of(shunt_fixture(part("C", 6.37e-6))),
    "series L": _of(series_fixture(part("L", 15.9e-3))),
    "shunt L": _of(shunt_fixture(part("L", 3.98e-3))),
    "bridge": (BRIDGE, 2),
    "ringing bridge": (RINGING_BRIDGE, 3),
    "LC low-pass": (LC_LOWPASS_5, 3),
    "twin-T": (TWIN_T, 4),
    "RC ladder": (RC_LADDER_3, node_count(RC_LADDER_3)),
    "resistor chain": (RESISTOR_CHAIN_4, node_count(RESISTOR_CHAIN_4)),
}
CIRCUITS = RESISTIVE | REACTIVE

# a capacitor to ground written with ground as its first pin
UPSIDE_DOWN = (
    Part("Vs", "V", 1, 0, 50.0),
    Part("C1", "C", 0, 1, 1e-6),
    Part("RL", "R", 1, 0, 1e3),
)


def source_words(volts: float, count: int = SAMPLES, fmt: FixedFormat = FMT) -> np.ndarray:
    """Random words within +-volts, the two ends and zero included, then a square wave."""
    top = min(round(volts * (1 << fmt.frac_bits)), (1 << (fmt.word_bits - 1)) - 1)
    random = np.random.default_rng(1).integers(-top, top, count // 2 - 3)
    square = np.where(np.arange(count - count // 2) // HOLD % 2 == 0, top, -top)
    return np.concatenate([[0, top, -top], random, square])


def words_of(name: str) -> np.ndarray:
    return source_words(FULL_SCALE_V if name in RESISTIVE else SIGNAL_V)


def model_run(net, node, words, ticks, fmt=FMT, sample_rate_hz=DEFAULT_SAMPLE_RATE_HZ):
    result = simulate_fixed(
        net,
        lambda n: words[n] / (1 << fmt.frac_bits),
        len(words),
        ticks=ticks,
        observe_node=node,
        fmt=fmt,
        sample_rate_hz=sample_rate_hz,
    )
    assert result.fits_registers(fmt), "the Verilog wraps where the model does not"
    return result


def model_words(net, node, words, ticks, **settings) -> list[int]:
    """What the integer model says, in LSB."""
    result = model_run(net, node, words, ticks, **settings)
    one_volt = 1 << settings.get("fmt", FMT).frac_bits
    return [int(x) for x in np.round(result.output * one_volt)]


def verilog_words(top: str, words: np.ndarray, work: Path, fmt: FixedFormat = FMT) -> list[int]:
    """Simulate ``top`` with the modules of rtl/ and the testbench."""
    (work / "wave_circuit.v").write_text(top, encoding="utf-8")
    (work / "in.txt").write_text("".join(f"{w}\n" for w in words), encoding="ascii")
    sources = [RTL / "wave_part.v", RTL / "wave_net.v", RTL / "wave_tb.v", work / "wave_circuit.v"]
    built = subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-Wall",
            f"-Pwave_tb.W={fmt.word_bits}",
            *("-o", str(work / "sim")),
            *map(str, sources),
        ],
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
    (net, node), words = CIRCUITS[name], words_of(name)
    top = verilog_of(net, node, ticks)

    assert verilog_words(top, words, tmp_path) == model_words(net, node, words, ticks)


@needs_iverilog
@pytest.mark.parametrize("shift", [1, 2, 3, 4])
@pytest.mark.parametrize("name", ["series C", "twin-T"])
def test_wider_links_of_a_floating_capacitor_match_too(name, shift, tmp_path):
    (net, node), words = CIRCUITS[name], words_of(name)
    fmt = FixedFormat(capacitor_link_shift=shift)
    top = verilog_of(net, node, ticks=3, fmt=fmt)

    assert verilog_words(top, words, tmp_path) == model_words(net, node, words, 3, fmt=fmt)


@needs_iverilog
def test_another_sample_rate_gives_the_same_bits(tmp_path):
    (net, node), words = CIRCUITS["bridge"], words_of("bridge")
    top = verilog_of(net, node, ticks=3, sample_rate_hz=96_000.0)

    expected = model_words(net, node, words, 3, sample_rate_hz=96_000.0)
    assert verilog_words(top, words, tmp_path) == expected


@needs_iverilog
def test_an_inductor_state_wider_than_a_wave_still_matches(tmp_path):
    # +-1.5 V drives 15 mA through the 1.5 kohm of the inductor's port: about 23 V of state,
    # which needs the top bit of the state register
    (net, node), words = CIRCUITS["series L"], source_words(1.5)
    result = model_run(net, node, words, ticks=5)
    assert result.state_magnitude >= 1 << FMT.word_bits, "the case is not exercised"

    top = verilog_of(net, node, ticks=5)

    assert verilog_words(top, words, tmp_path) == model_words(net, node, words, 5)


@needs_iverilog
def test_a_capacitor_grounded_by_its_first_pin_keeps_the_plain_links(tmp_path):
    fmt = FixedFormat(capacitor_link_shift=2)
    words = source_words(SIGNAL_V)
    top = verilog_of(UPSIDE_DOWN, 1, ticks=3, fmt=fmt)

    assert verilog_words(top, words, tmp_path) == model_words(UPSIDE_DOWN, 1, words, 3, fmt=fmt)


@needs_iverilog
@pytest.mark.parametrize("name", ["series R 1k", "bridge"])
def test_a_narrower_word_gives_the_same_bits(name, tmp_path):
    fmt = FixedFormat(word_bits=20, frac_bits=16, coef_bits=14)
    (net, node), words = CIRCUITS[name], source_words(SIGNAL_V, fmt=fmt)
    top = verilog_of(net, node, ticks=3, fmt=fmt)

    expected = model_words(net, node, words, 3, fmt=fmt)
    assert verilog_words(top, words, tmp_path, fmt=fmt) == expected


@needs_iverilog
def test_a_coefficient_off_by_one_is_caught(tmp_path):
    (net, node), words = CIRCUITS["series R 1k"], words_of("series R 1k")
    top = verilog_of(net, node, ticks=2)
    broken = re.sub(r"18'd(\d+)", lambda m: f"18'd{int(m[1]) + 1}", top, count=1)

    assert broken != top
    assert verilog_words(broken, words, tmp_path) != model_words(net, node, words, ticks=2)


@pytest.mark.parametrize("net", [DETECTOR, COMMON_EMITTER], ids=["diode", "transistor"])
def test_parts_that_are_not_written_yet_are_refused(net):
    with pytest.raises(ValueError, match="capacitors and inductors"):
        verilog_of(net, observe_node=1, ticks=2)


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"observe_node": 0}, "observe_node"),
        ({"observe_node": 3}, "observe_node"),
        ({"ticks": 0}, "ticks"),
        ({"sample_rate_hz": 0.0}, "sample_rate_hz"),
        ({"fmt": FixedFormat(rounding="floor")}, "rounding"),
        ({"fmt": FixedFormat(net_form="difference")}, "net_form"),
    ],
)
def test_settings_the_verilog_cannot_follow_are_refused(arguments, message):
    net, node = CIRCUITS["series R 1k"]
    settings = {"observe_node": node, "ticks": 2} | arguments
    with pytest.raises(ValueError, match=message):
        verilog_of(net, **settings)


def test_a_numpy_integer_is_a_tick_count_too():
    net, node = CIRCUITS["series R 1k"]

    assert verilog_of(net, node, ticks=np.int64(2)) == verilog_of(net, node, ticks=2)


def test_a_coefficient_that_went_negative_is_refused():
    # 11 pins on one net and 3 fraction bits: each weight rounds up to 1/8, 11 of them
    crowded = (Part("Vs", "V", 1, 0, 1e3),) + tuple(
        Part(f"R{k}", "R", 1, 0, 1e3) for k in range(10)
    )

    with pytest.raises(ValueError, match="coef_bits"):
        verilog_of(crowded, 1, ticks=2, fmt=FixedFormat(coef_bits=3))
