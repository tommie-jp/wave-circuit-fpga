"""Run LTspice on the decks of experiments/ltspice_decks.py and save V(out) as CSV.

LTspice is driven through the ltspice MCP server (it knows how to start LTspice and
read its .raw files), so this file is not run with the project's Python. In the MCP
server's ``run_code`` tool, with the project root as ROOT:

    exec(open(f"{ROOT}/experiments/ltspice_export.py").read())
    export(api, load_raw, ROOT)                      # every deck
    export(api, load_raw, ROOT, only="vna-series-d")  # the decks whose name starts so
    export(api, load_raw, ROOT, only="crystal-radio", grid_s=12.5e-9)

Each data/ltspice/<name>.csv gets two columns, time_s and V(out), one row per point
LTspice computed (plotwinsize=0 in the deck keeps LTspice from thinning them).
With ``grid_s`` the output is read on that grid instead (straight lines between
LTspice's points): a 20 MHz circuit stepped at 2.5 ns would fill megabytes otherwise.
The grid of each deck is in experiments/ltspice_decks.py (``DeckCase.grid_s``).
"""

from __future__ import annotations

from pathlib import Path


def export(api, load_raw, root: str, only: str = "vna-", grid_s: float | None = None) -> list[str]:
    """Run every spice/<only>*.cir and write data/ltspice/<name>.csv. Returns the names."""
    decks = sorted(Path(root, "spice").glob(f"{only}*.cir"))
    if not decks:
        raise FileNotFoundError(f"no deck in {root}/spice starts with {only!r}")
    job = api.run_experiments(circuits=[{"path": str(deck), "id": deck.stem} for deck in decks])
    if job.get("outcome") != "complete" or job.get("failures"):
        raise RuntimeError(f"LTspice did not finish every deck: {job.get('failures')}")
    for run in job["runs"]["items"]:
        raw = load_raw(job_id=job["job_id"], run_index=run["run_index"])
        # LTspice marks some points by storing their time negated
        times = [abs(float(t)) for t in raw.trace("time")]
        volts = [float(v) for v in raw.trace("V(out)")]
        if any(later < earlier for earlier, later in zip(times, times[1:], strict=False)):
            raise ValueError(f"{run['circuit']}: time does not increase")
        if grid_s is not None:
            times, volts = _on_grid(times, volts, grid_s)
        rows = "".join(f"{t!r},{v!r}\n" for t, v in zip(times, volts, strict=True))
        Path(root, "data", "ltspice", f"{run['circuit']}.csv").write_text("time_s,V(out)\n" + rows)
    return [deck.stem for deck in decks]


def _on_grid(times: list[float], volts: list[float], grid_s: float) -> tuple[list, list]:
    """Straight-line reading of (times, volts) every ``grid_s`` from 0 to the last time."""
    grid, read, k = [], [], 0
    for n in range(round(times[-1] / grid_s) + 1):
        t = min(n * grid_s, times[-1])
        while k + 1 < len(times) - 1 and times[k + 1] < t:
            k += 1
        span = times[k + 1] - times[k]
        part = (t - times[k]) / span if span > 0.0 else 0.0
        grid.append(t)
        read.append(volts[k] + (volts[k + 1] - volts[k]) * part)
    return grid, read
