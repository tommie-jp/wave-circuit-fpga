"""The Verilog of a circuit computes the same bits as the integer model.

The tests that simulate need iverilog and are skipped without it.
"""

import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from wavesim.diode import DiodeModel
from wavesim.fixed_sim import FixedFormat, diode_answer, diode_table, simulate_fixed
from wavesim.fixture import (
    diode,
    open_fixture,
    part,
    series_fixture,
    shunt_fixture,
    through_fixture,
)
from wavesim.netlist import (
    BRIDGE,
    CLIPPER,
    COMMON_EMITTER,
    CRYSTAL_RADIO,
    DEFAULT_SAMPLE_RATE_HZ,
    DETECTOR,
    DOUBLER,
    LC_LOWPASS_5,
    RC_LADDER_3,
    RESISTOR_CHAIN_4,
    RINGING_BRIDGE,
    SUPERHET_SAMPLE_RATE_HZ,
    TWIN_T,
    Part,
    node_count,
)
from wavesim.signals import crystal_radio_input
from wavesim.verilog import clocks_per_tick, verilog_of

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

# circuits with a diode: its answer comes from a table
DIODES = {
    "series diode": _of(series_fixture(diode())),
    "shunt diode": _of(shunt_fixture(diode())),
    "detector": (DETECTOR, 2),
    "clipper": (CLIPPER, 2),
    "doubler": (DOUBLER, 3),
}
DIODE_V = 2.0  # enough for a diode to conduct
# a diode with other constants: other words in the table, of the same widths
LEAKY = DiodeModel(saturation_current=1e-6, emission=1.1)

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


def model_run(net, node, words, ticks, fmt=FMT, sample_rate_hz=DEFAULT_SAMPLE_RATE_HZ, diode=None):
    result = simulate_fixed(
        net,
        lambda n: words[n] / (1 << fmt.frac_bits),
        len(words),
        ticks=ticks,
        observe_node=node,
        fmt=fmt,
        sample_rate_hz=sample_rate_hz,
        diode=diode,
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
    modules = ["wave_part.v", "wave_net.v", "wave_tb.v"]
    if "wave_diode #(" in top:
        modules.append("wave_diode.v")
    sources = [*(RTL / name for name in modules), work / "wave_circuit.v"]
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


@needs_iverilog
@pytest.mark.parametrize("ticks", [1, 2, 5])
@pytest.mark.parametrize("name", DIODES)
def test_a_diode_circuit_matches_bit_for_bit(name, ticks, tmp_path):
    (net, node), words = DIODES[name], source_words(DIODE_V)
    if ticks > 1:  # in one tick a sample the signal does not reach the doubler's diodes
        assert model_run(net, node, words, ticks).diode_seen_magnitude > ONE_VOLT // 2
    top = verilog_of(net, node, ticks)

    assert verilog_words(top, words, tmp_path) == model_words(net, node, words, ticks)


# rtl/wave_diode.v alone with its table: waves that no circuit would give it
DIODE_BENCH = """
module diode_tb;
    reg clk = 1'b0;
    always #5 clk = ~clk;
    reg signed [23:0] a_pos = 0, a_neg = 0;
    wire [11:0] address;
    wire [37:0] entry;
    wire signed [25:0] b_pos, b_neg;
    wave_diode_table u_table (.clk(clk), .address(address), .entry(entry));
    wave_diode u (.a_pos(a_pos), .a_neg(a_neg), .address(address), .entry(entry),
                  .b_pos(b_pos), .b_neg(b_neg));

    integer fin, fout, first, second;
    reg [8*1024-1:0] in_path, out_path;
    initial begin
        if (!$value$plusargs("in=%s", in_path) || !$value$plusargs("out=%s", out_path))
            $fatal(1);
        fin = $fopen(in_path, "r");
        fout = $fopen(out_path, "w");
        while ($fscanf(fin, "%d %d", first, second) == 2) begin
            a_pos = first;
            a_neg = second;
            @(negedge clk);                     // the table has read the entry
            $fwrite(fout, "%0d %0d\\n", b_pos, b_neg);
        end
        $finish;
    end
endmodule
"""


def diode_pairs() -> np.ndarray:
    """Waves of the two pins: the ends of a word in every combination, the edges of the
    steps of the table around 0, and random ones of every size."""
    top = 1 << (FMT.word_bits - 1)
    ends = [-top, -top + 1, -1, 0, 1, top - 2, top - 1]
    corners = [(a, b) for a in ends for b in ends]
    step = 1 << (FMT.diode_step_bits - 1)  # seen is twice the difference of the waves
    edges = [(k * step + d, 0) for k in range(-3, 4) for d in (-1, 0, 1)]
    random = np.random.default_rng(2)
    spread = [
        tuple(int(x) >> int(random.integers(0, 20)) for x in random.integers(-top, top, 2))
        for _ in range(4000)
    ]
    return np.array(corners + edges + spread, np.int64)


@needs_iverilog
@pytest.mark.parametrize("model", [DiodeModel(), LEAKY], ids=["default", "leaky"])
def test_the_diode_module_answers_like_the_integer_model_everywhere(model, tmp_path):
    pairs = diode_pairs()
    a_pos, a_neg = pairs[:, 0], pairs[:, 1]
    drop = diode_answer(diode_table(model, FMT), 2 * a_pos - 2 * a_neg, FMT)
    table = verilog_of(DETECTOR, 2, ticks=1, diode=model).split("module wave_circuit")[0]
    (tmp_path / "bench.v").write_text(table + DIODE_BENCH, encoding="utf-8")
    np.savetxt(tmp_path / "in.txt", pairs, fmt="%d")
    built = subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-o",
            str(tmp_path / "sim"),
            str(RTL / "wave_diode.v"),
            str(tmp_path / "bench.v"),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert built.returncode == 0, built.stderr

    plusargs = [f"+in={tmp_path / 'in.txt'}", f"+out={tmp_path / 'out.txt'}"]
    ran = subprocess.run(
        ["vvp", "-N", str(tmp_path / "sim"), *plusargs], capture_output=True, text=True, timeout=60
    )

    assert ran.returncode == 0, ran.stdout + ran.stderr
    got = np.loadtxt(tmp_path / "out.txt", dtype=np.int64)
    assert np.array_equal(got, np.stack([a_pos - drop, a_neg + drop], axis=1))


@needs_iverilog
def test_the_crystal_radio_matches_at_20_mhz(tmp_path):
    volts = np.array([crystal_radio_input(n) for n in range(600)])  # 30 us
    words = np.round(volts * ONE_VOLT).astype(np.int64)
    rate = SUPERHET_SAMPLE_RATE_HZ
    top = verilog_of(CRYSTAL_RADIO, 2, ticks=4, sample_rate_hz=rate)

    expected = model_words(CRYSTAL_RADIO, 2, words, 4, sample_rate_hz=rate)
    assert max(expected) > ONE_VOLT // 10, "nothing is detected"
    assert verilog_words(top, words, tmp_path) == expected


@needs_iverilog
def test_a_diode_with_other_constants_matches_too(tmp_path):
    (net, node), words = DIODES["detector"], source_words(DIODE_V)
    top = verilog_of(net, node, ticks=3, diode=LEAKY)

    assert verilog_words(top, words, tmp_path) == model_words(net, node, words, 3, diode=LEAKY)


@needs_iverilog
def test_a_narrower_diode_circuit_gives_the_same_bits(tmp_path):
    fmt = FixedFormat(
        word_bits=20, frac_bits=16, coef_bits=14, diode_seen_bits=22, diode_step_bits=10
    )
    (net, node), words = DIODES["detector"], source_words(DIODE_V, fmt=fmt)
    top = verilog_of(net, node, ticks=3, fmt=fmt)

    expected = model_words(net, node, words, 3, fmt=fmt)
    assert verilog_words(top, words, tmp_path, fmt=fmt) == expected


@needs_iverilog
def test_a_table_of_a_slightly_wrong_diode_is_caught(tmp_path):
    (net, node), words = DIODES["detector"], source_words(DIODE_V)
    top = verilog_of(net, node, ticks=3, diode=DiodeModel(saturation_current=1.01e-9))

    assert verilog_words(top, words, tmp_path) != model_words(net, node, words, ticks=3)


def test_a_tick_takes_two_clocks_only_with_a_diode():
    assert clocks_per_tick(BRIDGE) == 1
    assert clocks_per_tick(DETECTOR) == 2  # one for the tables to read, one to move


def test_a_transistor_is_not_written_yet():
    with pytest.raises(ValueError, match="capacitors, inductors and diodes"):
        verilog_of(COMMON_EMITTER, observe_node=1, ticks=2)


def test_a_table_index_that_is_not_a_slice_of_the_waves_is_refused():
    # the Verilog cuts the index out of the seen voltage, which has two bits more than a wave
    with pytest.raises(ValueError, match="diode_seen_bits"):
        verilog_of(DETECTOR, observe_node=2, ticks=2, fmt=FixedFormat(diode_seen_bits=24))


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
