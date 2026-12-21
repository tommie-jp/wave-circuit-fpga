"""Can the diode be a table? Replace its equation by a table with straight lines between entries.

A diode sees the line ``v = seen_voltage - seen_resistance * i`` on its pins and answers
with the current where its curve crosses that line. Its two links are fixed at 500 Ohm,
so ``seen_resistance`` is always 1 kOhm and the answer depends on ``seen_voltage`` alone:
a function of one variable, which an FPGA can keep in a block RAM.

Prints, for every circuit with diodes, the range of ``seen_voltage`` and the largest
change of the output when the equation is replaced by tables of several step sizes.
Still floating point: the entries are not rounded and the rest of the circuit is exact.

Run from the project root:  .venv/bin/python -m experiments.diode_table
"""

from __future__ import annotations

import numpy as np

from experiments.ltspice_decks import CASES
from wavesim.diode import DiodeModel
from wavesim.float_sim import DEFAULT_DIODE_LINK_OHM, InputSignal, simulate
from wavesim.netlist import CLIPPER, DETECTOR, DOUBLER, Netlist
from wavesim.signals import detector_sine

SEEN_RESISTANCE_OHM = 2.0 * DEFAULT_DIODE_LINK_OHM
SPAN_V = 32.0  # the table covers -32 V to +32 V
ENTRY_BITS = (10, 12, 14)  # 1024, 4096 and 16384 entries: steps of 62.5, 15.6 and 3.9 mV

# name, netlist, input, samples, output node, ticks (enough for the waves to settle)
Circuit = tuple[str, Netlist, InputSignal, int, int, int]
CIRCUITS: tuple[Circuit, ...] = (
    *(
        (case.name, case.net, case.signal, case.samples, case.node, 128)
        for case in CASES
        if "-d-" in case.name and not case.name.endswith("-rev")
    ),
    ("detector", DETECTOR, detector_sine, 241, 2, 64),
    ("clipper", CLIPPER, detector_sine, 241, 2, 64),
    ("doubler", DOUBLER, detector_sine, 241, 3, 128),
)


class TableDiode(DiodeModel):
    """A diode that looks its current up in a table and remembers what it was asked."""

    def __init__(self, entry_bits: int) -> None:
        super().__init__()
        exact = DiodeModel()
        voltages = np.linspace(-SPAN_V, SPAN_V, (1 << entry_bits) + 1)
        currents = [exact.current_on_line(float(v), SEEN_RESISTANCE_OHM) for v in voltages]
        object.__setattr__(self, "_voltages", voltages)
        object.__setattr__(self, "_currents", np.array(currents))
        object.__setattr__(self, "asked", [])

    def current_on_line(self, source_voltage: float, source_resistance: float) -> float:
        if abs(source_resistance - SEEN_RESISTANCE_OHM) > 1e-9:
            raise ValueError("the table is for the default diode links only")
        self.asked.append(source_voltage)
        return float(np.interp(source_voltage, self._voltages, self._currents))


def main() -> None:
    steps = "  ".join(f"{2e3 * SPAN_V / (1 << bits):6.1f} mV" for bits in ENTRY_BITS)
    print(f"{'circuit':26s} {'seen voltage (V)':>18s}   change of the output (mV), step {steps}")
    for name, net, signal, samples, node, ticks in CIRCUITS:
        exact = simulate(net, signal, samples, ticks=ticks, observe_node=node)
        changes, asked = [], []
        for bits in ENTRY_BITS:
            diode = TableDiode(bits)
            table = simulate(net, signal, samples, ticks=ticks, observe_node=node, diode=diode)
            changes.append(1e3 * float(np.abs(table - exact).max()))
            asked = diode.asked
        row = "  ".join(f"{change:9.4f}" for change in changes)
        print(f"{name:26s} {min(asked):+8.2f} .. {max(asked):+6.2f}   {row:>46s}")


if __name__ == "__main__":
    main()
