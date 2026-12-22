"""Synthesizes and places some circuits for the Tang Nano 20K and prints what
they use and how fast nextpnr says they run (docs/04). Nothing is written to a board.
Needs yosys and nextpnr-himbaechel on the PATH.

    python -m experiments.rtl_resources
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from wavesim.fixture import part, series_fixture, shunt_fixture
from wavesim.netlist import (
    BRIDGE,
    CLIPPER,
    CRYSTAL_RADIO,
    DEFAULT_SAMPLE_RATE_HZ,
    DETECTOR,
    DOUBLER,
    GROUND,
    LC_LOWPASS_5,
    SUPERHET_SAMPLE_RATE_HZ,
    TWIN_T,
    Netlist,
    pins_of,
)
from wavesim.verilog import verilog_of

RTL = Path(__file__).resolve().parents[1] / "rtl"
TOOLS = ("yosys", "nextpnr-himbaechel")
DEVICE = "GW2AR-LV18QN88C8/I7"
FAMILY = "GW2A-18C"
CLOCK_MHZ = 27  # the crystal of the board
REPORTED = ("LUT4", "ALU", "DFF", "MULT18X18", "MULT9X9", "BSRAM")


def _of(fixture) -> tuple[Netlist, int]:
    return fixture.net, fixture.output_node


# name -> (netlist, observed node)
CIRCUITS = {
    "series R": _of(series_fixture(part("R", 1e3))),
    "shunt R": _of(shunt_fixture(part("R", 1e3))),
    "series C": _of(series_fixture(part("C", 1.59e-6))),
    "series L": _of(series_fixture(part("L", 15.9e-3))),
    "bridge": (BRIDGE, 2),
    "LC low-pass": (LC_LOWPASS_5, 3),
    "twin-T": (TWIN_T, 4),
    "detector": (DETECTOR, 2),
    "clipper": (CLIPPER, 2),
    "doubler": (DOUBLER, 3),
    "crystal radio": (CRYSTAL_RADIO, 2),
}
# samples of the circuit a second, where it is not DEFAULT_SAMPLE_RATE_HZ
SAMPLE_RATES = {"crystal radio": SUPERHET_SAMPLE_RATE_HZ}


def _run(command: list[str]) -> str:
    done = subprocess.run(command, capture_output=True, text=True, timeout=600)
    if done.returncode != 0:
        raise SystemExit(f"{command[0]} failed:\n{(done.stdout + done.stderr)[-2000:]}")
    return done.stdout + done.stderr


def place(verilog: str, work: Path) -> str:
    """The log of nextpnr for ``verilog`` inside rtl/pnr_wrap.v."""
    circuit = work / "wave_circuit.v"
    circuit.write_text(verilog, encoding="utf-8")
    netlist = work / "netlist.json"
    modules = ["wave_part.v", "wave_net.v", "pnr_wrap.v"]
    if "wave_diode #(" in verilog:
        modules.append("wave_diode.v")
    sources = [*(RTL / name for name in modules), circuit]
    synth = f"synth_gowin -family gw2a -top pnr_wrap -json {netlist}"
    _run(["yosys", "-q", "-p", synth, *map(str, sources)])
    return _run(
        [
            "nextpnr-himbaechel",
            *("--json", str(netlist), "--write", str(work / "placed.json")),
            *("--device", DEVICE, "--vopt", f"family={FAMILY}"),
            *("--vopt", f"cst={RTL / 'pnr_wrap.cst'}", "--freq", str(CLOCK_MHZ)),
        ]
    )


def summary(log: str) -> str:
    used = {
        name: f"{m[1]}/{m[2]}"
        for name in REPORTED
        if (m := re.search(rf"\b{name}:\s+(\d+)/\s*(\d+)", log))
    }
    speed = re.findall(r"Max frequency for clock '[^']+': ([\d.]+) MHz", log)
    return "  ".join(f"{k} {v}" for k, v in used.items()) + f"  max {speed[-1]} MHz"


def main() -> None:
    missing = [tool for tool in TOOLS if shutil.which(tool) is None]
    if missing:
        raise SystemExit(f"not on the PATH: {', '.join(missing)}")
    for name, (net, node) in CIRCUITS.items():
        pins = sum(pin != GROUND for element in net for pin in pins_of(element))
        rate = SAMPLE_RATES.get(name, DEFAULT_SAMPLE_RATE_HZ)
        verilog = verilog_of(net, node, ticks=2, sample_rate_hz=rate)
        with tempfile.TemporaryDirectory() as work:
            print(f"{name:12s} pins {pins:2d}  {summary(place(verilog, Path(work)))}", flush=True)


if __name__ == "__main__":
    main()
