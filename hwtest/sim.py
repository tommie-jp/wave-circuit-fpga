"""The board replaced by iverilog: the same top module, read through the model of GW_JTAG."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .design import Design, circuit_verilog, top_verilog
from .workbook import JTAG_BUS, JTAG_MODEL

RTL = Path(__file__).resolve().parents[1] / "rtl"


def sim_command(
    design: Design, work: Path, workbook: Path, build_mark: int, broken: str | None = None
) -> list[str]:
    """Compile the simulation into ``work`` and return the command that runs it."""
    top = work / "top.v"
    circuit = work / "wave_circuit.v"
    top.write_text(top_verilog(design, broken), encoding="utf-8")
    circuit.write_text(circuit_verilog(design, broken), encoding="utf-8")
    sources = [
        *(RTL / name for name in ("wave_part.v", "wave_net.v", "wave_meter.v", "meter_tb.v")),
        top,
        circuit,
        workbook / JTAG_BUS,
        workbook / JTAG_MODEL,
    ]
    out = work / "sim"
    built = subprocess.run(
        ["iverilog", "-g2012", f"-DHW_BUILD=32'h{build_mark:08x}", "-o", str(out)]
        + [str(s) for s in sources],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if built.returncode != 0:
        raise RuntimeError(f"iverilog failed:\n{built.stderr[-2000:]}")
    return ["vvp", "-N", str(out)]
