"""Numbers behind the graphs of docs/07: CSV files for the points, text for the lines.

Run from the project root:  .venv/bin/python -m experiments.memo_figures
Writes docs/07-wdf-*.csv (the circles of the graphs; 07-wdf-astable also as *.en.csv)
and prints the point lists
that are pasted into the ```graph fences (LTspice curves, error per tick).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from wavesim.float_sim import WaveNetwork, simulate
from wavesim.links import adapted_links
from wavesim.ltspice import load_waveform
from wavesim.netlist import (
    ASTABLE,
    BRIDGE,
    COLPITTS,
    DEFAULT_SAMPLE_RATE_HZ,
    SCHMITT,
    Netlist,
    resistor_chain,
)
from wavesim.signals import schmitt_inputs, supply_only

DOCS = Path(__file__).resolve().parent.parent / "docs"
RATE = DEFAULT_SAMPLE_RATE_HZ
ERROR_FLOOR = 1e-12  # the log axis cannot show an error of exactly 0


def write_csv(
    name: str,
    header: str,
    time_ms: np.ndarray,
    *columns: np.ndarray,
    english_header: str | None = None,
) -> None:
    """Write the CSV. With ``english_header``, also write ``*.en.csv`` for the English note.

    The column names become the legend of the graph, so a column named in Japanese needs an
    English copy; the rows are the same.
    """
    table = np.stack([time_ms, *columns], axis=1)
    copies = {name: header}
    if english_header is not None:
        copies[name.removesuffix(".csv") + ".en.csv"] = english_header
    for file_name, file_header in copies.items():
        np.savetxt(
            DOCS / file_name, table, delimiter=",", header=file_header, comments="", fmt="%.4f"
        )
        print(f"wrote docs/{file_name} ({len(table)} rows)")


def print_points(title: str, x: np.ndarray, y: np.ndarray, fmt: str = "{:.4f} {:.4f}") -> None:
    print(f"\n# {title}")
    for a, b in zip(x, y, strict=True):
        print("    - " + fmt.format(a, b))


def ltspice_points(name: str, start_ms: float, end_ms: float, step_ms: float) -> None:
    time, voltage = load_waveform(name)
    wanted = np.arange(start_ms, end_ms + step_ms / 2.0, step_ms)
    print_points(f"LTspice {name}", wanted, np.interp(wanted / 1e3, time, voltage))


def waveform_graphs() -> None:
    time_ms = np.arange(2400) / RATE * 1e3
    out = simulate(SCHMITT, schmitt_inputs, 2400, 32, 7, match_transistor_links=True)
    write_csv("07-wdf-schmitt.csv", "時間 (ms),WDF 32 tick (V)", time_ms[::24], out[::24])
    ltspice_points("schmitt", 0.0, 50.0, 0.25)

    samples = 1920  # 40 ms
    time_ms = np.arange(samples) / RATE * 1e3
    matched = simulate(ASTABLE, supply_only, samples, 128, 2, match_transistor_links=True)
    fixed = simulate(ASTABLE, supply_only, samples, 64, 2)
    shown = slice(960, samples, 6)  # from 20 ms
    write_csv(
        "07-wdf-astable.csv",
        "時間 (ms),相手に合わせる 128 tick (V),500 Ω 64 tick (V)",
        time_ms[shown],
        matched[shown],
        fixed[shown],
        english_header="Time (ms),Matched lines 128 tick (V),500 Ω 64 tick (V)",
    )
    ltspice_points("astable", 20.0, 40.0, 0.1)

    samples = 576  # 12 ms; the oscillation takes about 5 ms to grow
    time_ms = np.arange(samples) / RATE * 1e3
    out = simulate(COLPITTS, supply_only, samples, 64, 3, match_transistor_links=True)
    shown = slice(240, samples, 2)  # from 5 ms
    write_csv("07-wdf-colpitts.csv", "時間 (ms),WDF 64 tick (V)", time_ms[shown], out[shown])
    ltspice_points("colpitts", 5.0, 12.0, 0.025)


def error_per_tick(net: Netlist, ticks: int, **options: float | np.ndarray) -> np.ndarray:
    """Largest net-voltage error after each tick: 1 V on the source, waves from zero."""
    network = WaveNetwork(net, **options)
    sources = network.sources(1.0, np.zeros(network.part_count))
    waves = network.zero_waves()
    history = []
    for _ in range(4000):
        result = network.tick(waves, sources)
        waves = result.waves
        history.append(result.node_voltages)
    trace = np.array(history)
    return np.maximum(np.abs(trace[:ticks] - trace[-1]).max(axis=1), ERROR_FLOOR)


def error_graphs() -> None:
    ticks = np.arange(1, 61)
    for scale in (0.1, 0.5, 2.0):
        errors = error_per_tick(BRIDGE, 60, link_scale=scale)
        print_points(f"bridge, link = port x {scale}", ticks, errors, "{:.0f} {:.3e}")
    chain = resistor_chain(16)
    ticks = np.arange(1, 41)
    print_points("chain x16, port / 2", ticks, error_per_tick(chain, 40), "{:.0f} {:.3e}")
    adapted = error_per_tick(chain, 40, link_ohm=adapted_links(chain, 1))
    print_points("chain x16, adapted", ticks, adapted, "{:.0f} {:.3e}")


def main() -> None:
    waveform_graphs()
    error_graphs()


if __name__ == "__main__":
    main()
