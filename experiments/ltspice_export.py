"""Run LTspice on the decks of experiments/ltspice_decks.py and save V(out) as CSV.

LTspice is driven through the ltspice MCP server (it knows how to start LTspice and
read its .raw files), so this file is not run with the project's Python. In the MCP
server's ``run_code`` tool, with the project root as ROOT:

    exec(open(f"{ROOT}/experiments/ltspice_export.py").read())
    export(api, load_raw, ROOT)                      # every deck
    export(api, load_raw, ROOT, only="vna-series-d")  # the decks whose name starts so

Each data/ltspice/<name>.csv gets two columns, time_s and V(out), one row per point
LTspice computed (plotwinsize=0 in the deck keeps LTspice from thinning them).
"""

from __future__ import annotations

from pathlib import Path


def export(api, load_raw, root: str, only: str = "vna-") -> list[str]:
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
        rows = "".join(f"{t!r},{v!r}\n" for t, v in zip(times, volts, strict=True))
        Path(root, "data", "ltspice", f"{run['circuit']}.csv").write_text("time_s,V(out)\n" + rows)
    return [deck.stem for deck in decks]
