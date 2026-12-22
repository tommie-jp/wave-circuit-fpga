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
from hwtest.design import BROKEN, CIRCUITS, Design, circuit_verilog, design_of, top_verilog
from hwtest.expect import expected_of, source_words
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
from hwtest.workbook import find_workbook, load_tools
from wavesim.fixed_sim import simulate_fixed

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

    def __init__(self, design, expected, *, rate_hz=48_000.0, **faults):
        self.design, self.expected, self.rate_hz, self.faults = design, expected, rate_hz, faults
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


def test_source_is_the_same_every_time_and_stays_within_half_a_volt():
    words = source_words(1000)

    assert np.array_equal(words, source_words(1000))
    assert -(1 << 19) <= words.min() < -(1 << 18)
    assert (1 << 18) < words.max() < (1 << 19)
    assert len(set(words.tolist())) > 990


def test_expectation_is_what_the_integer_model_says(bridge):
    design, expected = bridge
    words = source_words(SAMPLES)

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


def test_each_broken_design_differs_from_the_healthy_one():
    design = design_of("bridge")
    healthy = circuit_verilog(design), top_verilog(design)

    for broken in BROKEN:
        assert (circuit_verilog(design, broken), top_verilog(design, broken)) != healthy, broken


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
    wire led, rst, start;
    wire signed [23:0] source;
    wire [31:0] rdata;
    wave_meter #(.BLINK_SAMPLES(3), .ALIVE_CLOCKS(20)) u (
        .clk(clk), .addr(7'd0), .we(1'b0), .wdata(32'd0), .rdata(rdata), .rst(rst),
        .start(start), .source(source), .done(done), .out(27'sd0), .led(led));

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
@pytest.mark.parametrize("name", ["bridge", "series-l", "twin-t"])
def test_the_simulated_board_passes(name, tmp_path):
    assert failed(simulate(quick(name), None, tmp_path)) == set()


@needs_simulation
@pytest.mark.parametrize(
    ("broken", "names"),
    [
        ("coef", {"crc", "first outputs"}),
        ("ticks", {"late", "busy clocks"}),
        ("rate", {"clocks"}),
    ],
    ids=BROKEN,
)
def test_each_broken_board_fails_where_it_should(broken, names, tmp_path):
    assert failed(simulate(quick("bridge"), broken, tmp_path)) >= names
