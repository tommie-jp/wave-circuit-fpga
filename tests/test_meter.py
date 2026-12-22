"""The real-time measurement over JTAG (docs/12), without a board.

Stage 1 talks to a fake meter written in Python: the judge must pass a healthy one and
fail each kind of fault. Stage 2 simulates the Verilog that goes onto the board and reads
it through the simulation model of GW_JTAG, in the same words as OpenOCD. Stage 2 needs
iverilog and a checkout of tommie-circuit-workbook (see hwtest/workbook.py).
"""

import json
import shutil
import subprocess
import zlib
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from hwtest import run
from hwtest.design import CIRCUITS, Design, circuit_verilog, design_of, top_verilog
from hwtest.expect import expected_of
from hwtest.meter import (
    CannotMeasure,
    Check,
    Register,
    Status,
    clocks_at,
    default_timeout,
    judge,
    measure,
)
from hwtest.sim import sim_command
from hwtest.source import Am, Noise
from hwtest.workbook import find_workbook, load_tools
from wavesim.fixed_sim import simulate_fixed
from wavesim.signals import crystal_radio_input

SAMPLES = 200
BUILD_MARK = 0x1234ABCD
WORKBOOK = find_workbook()

needs_simulation = pytest.mark.skipif(
    shutil.which("iverilog") is None or WORKBOOK is None,
    reason="needs iverilog and tommie-circuit-workbook",
)


def quick(name: str) -> Design:
    """A short sample period and a small memory, so a simulation takes seconds."""
    return design_of(name, ticks=5).for_simulation()


class FakeMeter:
    """A healthy rtl/wave_meter.v in Python, until a fault is asked for."""

    def __init__(self, design, expected, *, rate_hz=None, **faults):
        self.design, self.expected, self.faults = design, expected, faults
        self.rate_hz = design.strobe_hz if rate_hz is None else rate_hz
        self.seconds = 0.0
        self.index = 0

    def now(self) -> float:
        return self.seconds

    def sleep(self, seconds: float) -> None:
        self.seconds += seconds

    def transact(self, asks):
        return [self._one(address, value) for address, value in asks]

    def _one(self, address, value):
        samples = self.expected.samples + 5 + int(self.seconds * self.rate_hz)
        words = list(self.expected.words)
        if "wrong_word" in self.faults:
            words[self.faults["wrong_word"]] += 1
        done = Status.RUNNING | Status.MEM_FULL | Status.CRC_DONE | Status.ALIVE
        if self.faults.get("unfinished"):
            done = Status.RUNNING
        if self.faults.get("stopped"):
            done &= ~Status.ALIVE
        if address == Register.MEM:
            self.index = value if value is not None else self.index
            return words[self.index] & 0xFFFFFFFF
        identity = self.design.id_value
        return {
            Register.BUILD: self.faults.get("build", BUILD_MARK),
            Register.ID_HIGH: identity >> 32,
            Register.ID_LOW: identity & 0xFFFFFFFF,
            Register.CTRL: 0,
            Register.STATUS: int(done),
            Register.SAMPLES: samples,
            Register.CLOCKS: clocks_at(samples, self.design.step, self.design.mod)
            + self.faults.get("clocks_off", 0),
            Register.BUSY_MAX: self.faults.get("busy", self.expected.busy),
            Register.LATE: self.faults.get("late", 0),
            Register.CRC_END: self.expected.samples,
            Register.CRC: self.faults.get("crc", self.expected.crc),
            Register.MEM_START: 0,
        }[address]


@pytest.fixture(scope="module")
def bridge():
    design = quick("bridge")
    return design, expected_of(design, SAMPLES)


def read_fake(design, expected, **faults):
    fake = FakeMeter(design, expected, **faults)
    reading = measure(
        fake,
        design,
        expected.samples,
        BUILD_MARK,
        rate_seconds=2.0,
        timeout=0.05,
        clock=fake.now,
        sleep=fake.sleep,
    )
    return judge(reading, expected)


def failed(checks) -> set[str]:
    return {check.name for check in checks if not check.ok}


def test_noise_is_the_same_every_time_and_stays_within_half_a_volt():
    words = Noise(20).words(1000)

    assert np.array_equal(words, Noise(20).words(1000))
    assert -(1 << 19) <= words.min() < -(1 << 18)
    assert (1 << 18) < words.max() < (1 << 19)
    assert len(set(words.tolist())) > 990


def test_a_diode_gets_four_times_the_noise_of_a_linear_circuit():
    assert design_of("bridge").source == Noise(20)  # +-0.5 V
    assert design_of("detector").source == Noise(22)  # +-2 V, or it hardly conducts


def test_the_am_source_is_the_signal_of_the_crystal_radio():
    words = design_of("crystal-radio").source.words(8000)  # 0.4 ms, two cycles of the tone
    volts = [crystal_radio_input(n) for n in range(8000)]

    assert words[0] == 0
    # its sine table has 1024 steps a turn
    assert np.abs(words / (1 << 20) - volts).max() < 0.01


def test_the_radio_is_strobed_far_slower_than_it_samples():
    design = design_of("crystal-radio")

    assert design.sample_rate_hz == 20e6
    assert design.strobe_hz == 27e6 / 72  # 32 ticks of 2 clocks, and 8 to spare
    assert ".BLINK_SAMPLES(187500)" in top_verilog(design)  # LED0 still changes twice a second
    assert ".BLINK_SAMPLES(24000)" in top_verilog(design_of("bridge"))


def test_a_diode_circuit_takes_two_clocks_a_tick():
    assert expected_of(quick("detector"), 10).busy == 12  # 5 ticks x 2, the store and `done`
    assert replace(design_of("detector"), ticks=279).ticks == 279
    with pytest.raises(ValueError, match="sample period"):
        replace(design_of("detector"), ticks=280)


def test_the_rate_is_judged_against_the_strobe_of_the_design():
    design = replace(design_of("crystal-radio", ticks=5), depth=64)
    expected = expected_of(design, SAMPLES)

    assert failed(read_fake(design, expected, rate_hz=design.strobe_hz)) == set()
    assert failed(read_fake(design, expected, rate_hz=48_000.0)) == {"rate"}


# the source module of the board against the words Python expects
SOURCE_BENCH = """
`timescale 1ns / 1ps
module source_tb;
    reg clk = 1'b0;
    always #5 clk = ~clk;
    reg rst = 1'b1, advance = 1'b0;
    wire signed [23:0] source_next;
%s
    integer n;
    initial begin
        @(negedge clk); rst = 1'b0;
        repeat (4) @(negedge clk);
        for (n = 0; n < 300; n = n + 1) begin
            $display("%%0d", source_next);
            advance = 1'b1; @(negedge clk); advance = 1'b0;
            repeat (4) @(negedge clk);
        end
        $finish(0);
    end
endmodule
%s
"""


@pytest.mark.skipif(shutil.which("iverilog") is None, reason="iverilog is not installed")
@pytest.mark.parametrize(
    "source",
    [Noise(20), Noise(22), Am(594e3, 5e3, 20e6), Am(594e3, 200e3, 20e6)],
    ids=["noise 20", "noise 22", "am", "am fast tone"],  # the fast tone moves within 300 samples
)
def test_the_source_module_makes_the_words_python_expects(source, tmp_path):
    bench = tmp_path / "source_tb.v"
    bench.write_text(SOURCE_BENCH % (source.instance(24), source.tables()), encoding="utf-8")
    module = Path(__file__).resolve().parents[1] / "rtl" / source.rtl
    out = tmp_path / "source"
    built = subprocess.run(
        ["iverilog", "-g2012", "-o", str(out), str(module), str(bench)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert built.returncode == 0, built.stderr

    ran = subprocess.run(["vvp", "-N", str(out)], capture_output=True, text=True, timeout=60)

    assert [int(x) for x in ran.stdout.split()] == source.words(300).tolist()


def test_expectation_is_what_the_integer_model_says(bridge):
    design, expected = bridge
    words = Noise(20).words(SAMPLES)

    result = simulate_fixed(
        design.net, lambda n: words[n] / (1 << 20), SAMPLES, ticks=5, observe_node=design.node
    )
    outputs = np.round(result.output * (1 << 20)).astype("<i4")

    assert expected.words == tuple(outputs[: design.depth].tolist())
    assert expected.crc == zlib.crc32(outputs.tobytes())
    assert expected.busy == 7


def test_a_healthy_meter_passes(bridge):
    assert failed(read_fake(*bridge)) == set()


@pytest.mark.parametrize(
    ("faults", "names"),
    [
        ({"late": 3}, {"late"}),
        ({"busy": 8}, {"busy clocks"}),
        ({"clocks_off": 1}, {"clocks"}),
        ({"crc": 1}, {"crc"}),
        ({"wrong_word": 7}, {"first outputs"}),
        ({"rate_hz": 24_000.0}, {"rate"}),
        ({"stopped": True}, {"alive"}),
    ],
    ids=["late", "busy", "clocks", "crc", "word", "rate", "alive"],
)
def test_each_fault_fails_its_own_check(bridge, faults, names):
    assert failed(read_fake(*bridge, **faults)) == names


def test_a_circuit_that_never_finishes_fails(bridge):
    assert "finished" in failed(read_fake(*bridge, unfinished=True))


def test_another_build_on_the_board_cannot_be_measured(bridge):
    with pytest.raises(CannotMeasure, match="build"):
        read_fake(*bridge, build=1)


def test_the_first_wrong_output_is_named(bridge):
    check = next(c for c in read_fake(*bridge, wrong_word=7) if c.name == "first outputs")

    assert check.got.startswith("sample 7: ")


def test_the_board_runs_at_48_khz():
    design = design_of("bridge")

    assert (design.step, design.mod) == (2, 1125)  # 27 MHz x 2 / 1125
    assert clocks_at(0, 2, 1125) == 562
    assert clocks_at(1, 2, 1125) == 1124


@pytest.mark.parametrize("name", CIRCUITS)
def test_every_circuit_has_an_id_that_fits_two_registers(name):
    design = design_of(name)

    assert len(design.case_id.encode()) <= 8
    assert design.id_value < 1 << 64


@pytest.mark.parametrize("name", ["bridge", "detector"])
def test_each_broken_design_differs_from_the_healthy_one(name):
    design = design_of(name)
    healthy = circuit_verilog(design), top_verilog(design)

    for broken in design.broken_kinds:
        assert (circuit_verilog(design, broken), top_verilog(design, broken)) != healthy, broken


def test_only_a_circuit_with_a_diode_has_a_table_to_get_wrong():
    assert "table" in design_of("detector").broken_kinds
    assert "table" not in design_of("bridge").broken_kinds
    with pytest.raises(ValueError, match="no diode"):
        circuit_verilog(design_of("bridge"), "table")


@pytest.mark.parametrize(("design", "most"), [("board", 558), ("simulation", 44)])
def test_ticks_must_end_before_the_next_sample_strobe(design, most):
    # one tick more and `done` meets the next strobe: the snapshot would miss that sample
    shape = design_of("bridge") if design == "board" else design_of("bridge").for_simulation()

    assert replace(shape, ticks=most).ticks == most
    with pytest.raises(ValueError, match="sample period"):
        replace(shape, ticks=most + 1)


def test_the_wait_grows_with_the_samples():
    assert default_timeout(48_000) >= 30
    # a board that loses every other sample takes twice the time of the samples
    assert default_timeout(4_800_000) > 2 * 100


class NoBoard(Exception):
    pass


@pytest.fixture
def runner(monkeypatch, tmp_path):
    """``hwtest.run`` with the workbook replaced and the simulation under our control."""
    tools = SimpleNamespace(CannotMeasure=NoBoard), SimpleNamespace()
    monkeypatch.setattr(run, "find_workbook", lambda: tmp_path)
    monkeypatch.setattr(run, "load_tools", lambda root: tools)
    monkeypatch.setattr(run, "RECORDS", tmp_path / "records")

    def with_simulation(answer):
        def simulate(*_):
            if isinstance(answer, Exception):
                raise answer
            return 1, answer

        monkeypatch.setattr(run, "_in_simulation", simulate)
        return run.main(["bridge", "--sim"])

    return with_simulation


@pytest.mark.parametrize(
    ("answer", "code"),
    [
        ([Check("crc", True, 1, 1)], 0),
        ([Check("crc", False, 1, 2)], 1),
        (CannotMeasure("another circuit"), 2),
        (NoBoard("no board"), 2),
        (RuntimeError("iverilog failed"), 2),
        (FileNotFoundError("no iverilog"), 2),
        (ValueError("does not fit the registers"), 2),
    ],
    ids=["pass", "fail", "other circuit", "no board", "tool", "no tool", "registers"],
)
def test_the_exit_code_says_fail_only_for_a_verdict(runner, answer, code):
    assert runner(answer) == code


def test_a_run_that_cannot_measure_does_not_leave_the_last_pass_behind(runner, tmp_path):
    record = tmp_path / "records" / "bridge-simulation.json"
    runner([Check("crc", True, 1, 1)])
    assert json.loads(record.read_text(encoding="utf-8"))["passed"] is True

    runner(NoBoard("no board"))

    again = json.loads(record.read_text(encoding="utf-8"))
    assert again["passed"] is None
    assert "no board" in again["message"]


@pytest.mark.parametrize("samples", ["0", "-5", "5000000", "many"])
def test_a_sample_count_out_of_range_is_refused(runner, samples, monkeypatch):
    def never(*_):
        raise AssertionError("the run started")

    monkeypatch.setattr(run, "_in_simulation", never)  # not the model on millions of samples
    with pytest.raises(SystemExit) as stopped:
        run.main(["bridge", "--sim", "--samples", samples])

    assert stopped.value.code == 2


# LED0 of the board is `led` of the meter: it blinks by the samples that end, so it stops
# with the circuit and slows down with it
LED_BENCH = """
`timescale 1ns / 1ps
module led_tb;
    reg clk = 1'b0;
    always #5 clk = ~clk;
    reg done = 1'b0;
    wire led, rst, start, advance;
    wire signed [23:0] source;
    wire [31:0] rdata;
    wave_meter #(.BLINK_SAMPLES(3), .ALIVE_CLOCKS(20)) u (
        .clk(clk), .addr(7'd0), .we(1'b0), .wdata(32'd0), .rdata(rdata), .rst(rst),
        .start(start), .source(source), .advance(advance), .source_next(24'sd0),
        .done(done), .out(27'sd0), .led(led));

    task sample;
        begin
            done = 1'b1; @(negedge clk); done = 1'b0; @(negedge clk);
        end
    endtask

    initial begin
        repeat (5) @(negedge clk);
        $display("%b", led);                 // no sample yet: off
        sample; $display("%b", led);         // 1 sample: on
        sample; $display("%b", led);         // 2: still on
        sample; $display("%b", led);         // 3: off
        sample; sample; $display("%b", led); // 5: still off
        sample; $display("%b", led);         // 6: on again
        repeat (25) @(negedge clk);
        $display("%b", led);                 // the samples stopped: off
        $finish(0);
    end
endmodule
"""


@pytest.mark.skipif(shutil.which("iverilog") is None, reason="iverilog is not installed")
def test_the_led_blinks_only_while_samples_keep_ending(tmp_path):
    bench = tmp_path / "led_tb.v"
    bench.write_text(LED_BENCH, encoding="utf-8")
    meter = Path(__file__).resolve().parents[1] / "rtl" / "wave_meter.v"
    out = tmp_path / "led"
    built = subprocess.run(
        ["iverilog", "-g2012", "-o", str(out), str(meter), str(bench)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert built.returncode == 0, built.stderr

    ran = subprocess.run(["vvp", "-N", str(out)], capture_output=True, text=True, timeout=60)

    assert ran.stdout.split() == ["0", "1", "1", "0", "0", "1", "0"]


def test_the_top_module_drives_led0_of_the_board():
    design = design_of("bridge")
    constraints = (Path(__file__).resolve().parents[1] / "rtl" / "meter.cst").read_text()

    assert "assign led_n = !led;" in top_verilog(design)  # the LED lights on a 0
    assert 'IO_LOC "led_n" 15;' in constraints


def simulate(design, broken, tmp_path, samples=SAMPLES):
    _, hw_jtag = load_tools(WORKBOOK)
    expected = expected_of(design, samples)
    command = sim_command(design, tmp_path, WORKBOOK, BUILD_MARK, broken)
    with hw_jtag.Link(command, timeout=120) as link:
        return judge(measure(link, design, samples, BUILD_MARK, timeout=120), expected)


@needs_simulation
def test_the_strobe_of_the_board_passes_too(tmp_path):
    # 2/1125: sample periods of 562 and 563 clocks in turn
    design = replace(design_of("series-r", ticks=5), depth=64)

    assert failed(simulate(design, None, tmp_path, samples=40)) == set()


@needs_simulation
@pytest.mark.parametrize(
    "name", ["bridge", "series-l", "twin-t", "detector", "doubler", "crystal-radio"]
)
def test_the_simulated_board_passes(name, tmp_path):
    assert failed(simulate(quick(name), None, tmp_path)) == set()


@needs_simulation
@pytest.mark.parametrize(
    ("circuit", "broken", "names"),
    [
        ("bridge", "coef", {"crc", "first outputs"}),
        ("bridge", "ticks", {"late", "busy clocks"}),
        ("bridge", "rate", {"clocks"}),
        ("detector", "ticks", {"late", "busy clocks"}),
        ("detector", "table", {"crc", "first outputs"}),
    ],
    ids=["coef", "ticks", "rate", "diode ticks", "table"],
)
def test_each_broken_board_fails_where_it_should(circuit, broken, names, tmp_path):
    assert failed(simulate(quick(circuit), broken, tmp_path)) >= names


def test_a_circuit_without_a_diode_is_not_asked_to_break_its_table(runner, monkeypatch, tmp_path):
    def never(*_):
        raise AssertionError("the run started")

    monkeypatch.setattr(run, "_in_simulation", never)
    with pytest.raises(SystemExit) as stopped:
        run.main(["bridge", "--sim", "--broken", "table"])

    assert stopped.value.code == 2
    assert not (tmp_path / "records").exists()  # refused, not "cannot measure"
