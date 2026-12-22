"""Measures a circuit running on a Tang Nano 20K or in a simulation (docs/12): in real
time at 48 kHz, or for the crystal radio (20 MHz) slowed down, comparing the answers only.

    python -m hwtest.run bridge                 # build, write to SRAM, measure, judge
    python -m hwtest.run bridge --broken coef   # a design that must fail
    python -m hwtest.run bridge --sim           # the same through iverilog, no board
    python -m hwtest.run bridge --build-only    # synthesis and place and route only

Exit code: 0 pass, 1 fail, 2 could not be measured (tools, USB, another circuit).
Needs tommie-circuit-workbook (see hwtest/workbook.py); on the board also yosys,
nextpnr-himbaechel, gowin_pack, openFPGALoader and openocd on the PATH.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
import tempfile
import time
import traceback
from pathlib import Path
from types import ModuleType, SimpleNamespace

from experiments.rtl_resources import summary

from .design import BROKEN, CIRCUITS, DEFAULT_TICKS, Design, circuit_verilog, design_of, top_verilog
from .expect import expected_of
from .meter import CannotMeasure, Check, judge, measure
from .sim import sim_command
from .workbook import ENV, JTAG_BUS, find_workbook, load_tools

REPO = Path(__file__).resolve().parents[1]
RTL = REPO / "rtl"
RECORDS = REPO / "out" / "hwtest"
MAX_SAMPLES = 4_800_000  # 100 s; the 32-bit clock counter wraps after 159 s
SIM_SAMPLES = 200
RATE_SECONDS = 2.0  # between the two snapshots that are held against the PC clock
EXIT_PASS, EXIT_FAIL, EXIT_CANNOT_MEASURE = 0, 1, 2


def board_case(design: Design, broken: str | None) -> SimpleNamespace:
    """What ``hw.build`` of the workbook asks of a case."""
    return SimpleNamespace(
        ID=design.case_id,
        VERILOG=[*(str(RTL / name) for name in design.rtl_files), str(JTAG_BUS)],
        CST=[str(RTL / "meter.cst")],
        FREQ=27,
        external=lambda: {
            "wave_circuit.v": circuit_verilog(design, broken),
            "top.v": top_verilog(design, broken),
        },
    )


def _place_summary(bitstream: str) -> str:
    """What nextpnr used, and how fast it says each clock runs (the circuit's is
    ``u_bus.clk``; ``summary`` alone would show the JTAG clock)."""
    logs = sorted(Path(bitstream).parent.glob("nextpnr*.log"), key=lambda p: p.stat().st_mtime)
    log = logs[-1].read_text(encoding="utf-8")
    speeds = dict(re.findall(r"Max frequency for clock '([^']+)': ([\d.]+) MHz", log))
    used = summary(log).rsplit("  max ", 1)[0]
    return used + "".join(f"  {name} max {mhz} MHz" for name, mhz in sorted(speeds.items()))


def _sample_count(text: str) -> int:
    value = int(text)
    if not 1 <= value <= MAX_SAMPLES:
        raise argparse.ArgumentTypeError(f"must be 1 to {MAX_SAMPLES}")
    return value


def _on_board(args, design: Design, hw: ModuleType, hw_jtag: ModuleType, root: Path):
    """Returns (build mark, checks); checks is None with --build-only."""
    # build into out/ of this repository, not of the checkout
    hw.ROOT = str(REPO)  # type: ignore[attr-defined]
    with hw.lock_board():
        bitstream, mark = hw.build(board_case(design, args.broken), False, root=str(root))
        print(f"  build {mark:08x}: {_place_summary(bitstream)}", flush=True)
        if args.build_only:
            return mark, None
        print("  running the integer model for the expected outputs ...", flush=True)
        expected = expected_of(design, args.samples or design.board_samples)
        hw.find_port()  # attaches the board to WSL2 if need be
        hw.load(bitstream)  # SRAM only
        with hw_jtag.Link(hw_jtag.openocd_args(hw_jtag.SERVE), timeout=60) as link:
            reading = measure(link, design, expected.samples, mark, rate_seconds=RATE_SECONDS)
    return mark, judge(reading, expected)


def _in_simulation(args, design: Design, hw_jtag: ModuleType, root: Path):
    design = design.for_simulation()
    expected = expected_of(design, args.samples or SIM_SAMPLES)
    mark = 1
    with tempfile.TemporaryDirectory() as work:
        command = sim_command(design, Path(work), root, mark, args.broken)
        wait = 300 + expected.samples / 100  # a simulation is slow
        with hw_jtag.Link(command, timeout=300) as link:
            reading = measure(link, design, expected.samples, mark, timeout=wait)
    return mark, judge(reading, expected)


def _record(args, record: dict, lines: list[str]) -> None:
    """Keep the last answer for this circuit, so an old PASS never outlives a later run."""
    where = "simulation" if args.sim else "board"
    stem = f"{args.circuit}-{where}" + (f"-broken-{args.broken}" if args.broken else "")
    now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    record = {
        "time": now,
        "circuit": args.circuit,
        "where": where,
        "broken": args.broken,
        "ticks": args.ticks,
        **record,
    }
    RECORDS.mkdir(parents=True, exist_ok=True)
    (RECORDS / f"{stem}.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    text = "\n".join([now, *lines, record.get("tools", "")]) + "\n"
    (RECORDS / f"{stem}.txt").write_text(text, encoding="utf-8")


def _report(args, mark: int, checks: list[Check], seconds: float, tools: str) -> int:
    passed = all(check.ok for check in checks)
    where = "simulation" if args.sim else "board"
    broken = f", broken: {args.broken}" if args.broken else ""
    lines = [
        f"{args.circuit}: {'PASS' if passed else 'FAIL'} "
        f"({where}, build {mark:08x}, {args.ticks} ticks{broken}, {seconds:.1f} s)",
        *(f"  {'ok' if c.ok else 'NG'}  {c.name}: {c.got} (want {c.want})" for c in checks),
    ]
    print("\n".join(lines))
    record = {"build": f"{mark:08x}", "passed": passed, "checks": [vars(c) for c in checks]}
    _record(args, {**record, "tools": tools}, lines)
    return EXIT_PASS if passed else EXIT_FAIL


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("circuit", nargs="?", default="bridge", choices=list(CIRCUITS))
    parser.add_argument("--broken", choices=BROKEN, help="a design that must fail")
    parser.add_argument("--ticks", type=int, default=DEFAULT_TICKS)
    parser.add_argument("--samples", type=_sample_count, help="samples the CRC covers")
    parser.add_argument("--sim", action="store_true", help="simulate instead of using the board")
    parser.add_argument("--build-only", action="store_true", help="do not write to the board")
    args = parser.parse_args(argv)
    if args.sim and args.build_only:
        parser.error("--build-only is for the board")
    start = time.monotonic()
    known: tuple[type[Exception], ...] = (CannotMeasure,)  # errors that explain themselves
    try:
        root = find_workbook()
        if root is None:
            raise CannotMeasure(f"set {ENV} to a checkout of tommie-circuit-workbook")
        hw, hw_jtag = load_tools(root)
        known = (CannotMeasure, hw.CannotMeasure)
        design = design_of(args.circuit, args.ticks)
        if args.broken and args.broken not in design.broken_kinds:
            parser.error(f"--broken {args.broken}: {args.circuit} has no diode")
        if args.sim:
            mark, checks = _in_simulation(args, design, hw_jtag, root)
            tools = ""
        else:
            mark, checks = _on_board(args, design, hw, hw_jtag, root)
            tools = hw.tool_versions()
        if checks is None:
            return EXIT_PASS
        return _report(args, mark, checks, time.monotonic() - start, tools)
    except Exception as e:  # whatever went wrong, it is not a verdict: never exit with FAIL
        if not isinstance(e, known):
            traceback.print_exc()
        message = f"{args.circuit}: cannot measure: {e}"
        print(message, file=sys.stderr)
        if not args.build_only:
            _record(args, {"passed": None, "message": str(e)}, [message])
        return EXIT_CANNOT_MEASURE


if __name__ == "__main__":
    sys.exit(main())
