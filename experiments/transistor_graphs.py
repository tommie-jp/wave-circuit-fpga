"""Write what the graphs of the single transistor in docs/13 plot: output against input.

For the emitter follower and the common emitter, on the falling half of the input
triangle (2 V down to 0 V, after the supply has come up):

- docs/13-transistor-<name>.txt  LTspice's output as "- x y" lines, to paste under
  ``lines:`` in the graph fence (a graph fence joins the points of a line)
- docs/13-transistor-<name>.csv  the wave simulator's output every 0.1 V of input
  (floating point, matched transistor links, 256 ticks), drawn as circles

Run from the project root:  .venv/bin/python -m experiments.transistor_graphs
"""

from __future__ import annotations

from pathlib import Path

from wavesim.float_sim import simulate
from wavesim.ltspice import sample_waveform
from wavesim.netlist import COMMON_EMITTER, DEFAULT_SAMPLE_RATE_HZ, EMITTER_FOLLOWER, Netlist
from wavesim.signals import transistor_inputs

DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"
SAMPLES = 241
OUTPUT_NODE = 3
TICKS = 256
FALLING = range(240, 119, -1)  # the input goes from 0 V at sample 240 up to 2 V at sample 120
LINE_EVERY, CIRCLE_EVERY = 2, 6  # 1/30 V and 0.1 V of input

# file name: (netlist, name of the LTspice waveform)
CIRCUITS: dict[str, tuple[Netlist, str]] = {
    "follower": (EMITTER_FOLLOWER, "q-emitter-follower"),
    "common-emitter": (COMMON_EMITTER, "q-common-emitter"),
}


def main() -> None:
    for name, (net, waveform) in CIRCUITS.items():
        ltspice = sample_waveform(waveform, SAMPLES, DEFAULT_SAMPLE_RATE_HZ)
        wave = simulate(
            net, transistor_inputs, SAMPLES, TICKS, OUTPUT_NODE, match_transistor_links=True
        )
        line = [
            f"    - {transistor_inputs(n)[0]:.4g} {ltspice[n]:.4f}" for n in FALLING[::LINE_EVERY]
        ]
        circles = [f"{transistor_inputs(n)[0]:.4g},{wave[n]:.4f}" for n in FALLING[::CIRCLE_EVERY]]
        (DOCS_DIR / f"13-transistor-{name}.txt").write_text("\n".join(line) + "\n")
        header = "# computed by experiments/transistor_graphs.py, not measured\n入力 (V),出力 (V)\n"
        (DOCS_DIR / f"13-transistor-{name}.csv").write_text(header + "\n".join(circles) + "\n")
        print(f"wrote docs/13-transistor-{name}.txt and .csv")


if __name__ == "__main__":
    main()
