"""The board tools of the public repository tommie-jp/tommie-circuit-workbook: its JTAG
bus, the simulation model of GW_JTAG, and the Python that builds, loads and talks to the
board. They are used from a checkout, not copied.

Set TOMMIE_CIRCUIT_WORKBOOK to the checkout; without it, a checkout beside this one is used.
"""

from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path
from types import ModuleType

ENV = "TOMMIE_CIRCUIT_WORKBOOK"
TOOLS = Path("tests") / "fpga-hw"
JTAG_BUS = TOOLS / "rtl" / "hw-jtag.v"
JTAG_MODEL = TOOLS / "rtl" / "hw-jtag-model.v"
_REPO = Path(__file__).resolve().parents[1]


def find_workbook() -> Path | None:
    """The checkout, or None. A path given in the environment that is wrong is an error."""
    given = os.environ.get(ENV)
    root = Path(given).expanduser() if given else _REPO.parent / "tommie-circuit-workbook"
    if (root / JTAG_BUS).is_file():
        return root.resolve()
    if given:
        raise FileNotFoundError(f"{ENV}={given}: no {JTAG_BUS} there")
    return None


def load_tools(root: Path) -> tuple[ModuleType, ModuleType]:
    """The modules ``hw`` (build, load, lock) and ``hw_jtag`` (the link)."""
    tools = str(root / TOOLS)
    if tools not in sys.path:
        sys.path.append(tools)
    return importlib.import_module("hw"), importlib.import_module("hw_jtag")
