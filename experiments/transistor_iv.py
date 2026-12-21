"""Characteristic curves of the 2SC1815-GR model, from its equations and from LTspice.

The graphs of docs/13 (stage 6) that show what kind of part the transistor is:

- output characteristics: collector current against collector-emitter voltage, at a
  few fixed base currents
- Gummel plot: base and collector current against base-emitter voltage, at a fixed
  collector-emitter voltage (log scale; shows Is, BF and the knee current IKF)
- current gain: collector current over base current, against the collector current

The lines are the equations of ``wavesim/bjt.py`` (what the simulators compute); the
circles are LTspice's DC sweeps of the same model card. This script

- writes the LTspice decks spice/q-iv-output.cir and spice/q-iv-gummel.cir
- writes docs/13-transistor-iv-<graph>.txt, the lines as "- x y" rows to paste under
  ``lines:`` in the graph fences, one block per line with its key as a heading
- writes docs/13-transistor-iv-<graph>.csv, LTspice's values (from data/ltspice/) as
  the circles, once data/ltspice/q-iv-*.csv exist

LTspice itself is run through the ltspice MCP server (experiments/ltspice_export.py
explains how; ``export_iv`` below does the same for these two decks).

Run from the project root:  .venv/bin/python -m experiments.transistor_iv
"""

from __future__ import annotations

import csv
from pathlib import Path

from wavesim.bjt import SC1815_GR, BjtModel
from wavesim.ltspice import DATA_DIR, TRANSISTOR_MODEL_NAME, _transistor_model_lines

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "docs"
SPICE_DIR = ROOT / "spice"

BASE_CURRENTS_UA = (2, 4, 6, 8, 10)  # output characteristics, one curve each
OUTPUT_VCE_STOP_V, OUTPUT_VCE_STEP_V = 10.0, 0.05
GUMMEL_VCE_V = 5.0
GUMMEL_VBE_START_V, GUMMEL_VBE_STOP_V, GUMMEL_VBE_STEP_V = 0.4, 0.85, 0.005  # Ic reaches 200 mA
# LTspice puts 1e-12 S across every junction (docs/13, the diode's Gmin). At 0.4 V that
# would be a few percent of the base current, so the decks make it 1000 times smaller.
GMIN_S = 1e-15
_BISECTION_STEPS = 200


def base_current_and_collector_current(model: BjtModel, vbe: float, vce: float) -> tuple:
    """Base and collector current (A) with the emitter at 0 V."""
    cur = model.currents(vbe, vbe - vce)
    return cur.base, cur.collector


def collector_current_at_base_current(model: BjtModel, ib: float, vce: float) -> float:
    """Collector current (A) when ``ib`` flows into the base and the collector is at ``vce``."""
    low, high = 0.0, 1.2  # the base current rises with vbe at every vce
    for _ in range(_BISECTION_STEPS):
        middle = (low + high) / 2.0
        if base_current_and_collector_current(model, middle, vce)[0] < ib:
            low = middle
        else:
            high = middle
    return base_current_and_collector_current(model, (low + high) / 2.0, vce)[1]


def _steps(start: float, stop: float, step: float) -> list[float]:
    return [start + n * step for n in range(round((stop - start) / step) + 1)]


def output_curves(model: BjtModel = SC1815_GR) -> dict[int, list[tuple[float, float]]]:
    """Base current (µA) -> [(vce V, collector current mA)]."""
    vces = _steps(0.0, OUTPUT_VCE_STOP_V, OUTPUT_VCE_STEP_V)
    return {
        ua: [(v, 1e3 * collector_current_at_base_current(model, ua * 1e-6, v)) for v in vces]
        for ua in BASE_CURRENTS_UA
    }


def gummel_curves(model: BjtModel = SC1815_GR) -> list[tuple[float, float, float]]:
    """[(vbe V, base current A, collector current A)] at ``GUMMEL_VCE_V``."""
    vbes = _steps(GUMMEL_VBE_START_V, GUMMEL_VBE_STOP_V, GUMMEL_VBE_STEP_V)
    return [(v, *base_current_and_collector_current(model, v, GUMMEL_VCE_V)) for v in vbes]


def output_deck(model: BjtModel = SC1815_GR) -> str:
    first, last = BASE_CURRENTS_UA[0], BASE_CURRENTS_UA[-1]
    step = BASE_CURRENTS_UA[1] - BASE_CURRENTS_UA[0]
    vce_sweep = f"VVce 0 {OUTPUT_VCE_STOP_V:g} {OUTPUT_VCE_STEP_V:g}"
    return (
        "\n".join(
            [
                "* 2SC1815-GR output characteristics: collector current against Vce at fixed Ib",
                "IIb 0 b 0",
                "VVce c 0 0",
                f"QQ1 c b 0 {TRANSISTOR_MODEL_NAME}",
                *_transistor_model_lines(model),
                f".options gmin={GMIN_S:g}",
                f".dc {vce_sweep} IIb {first}u {last}u {step}u",
                ".end",
            ]
        )
        + "\n"
    )


def gummel_deck(model: BjtModel = SC1815_GR) -> str:
    return (
        "\n".join(
            [
                f"* 2SC1815-GR Gummel plot: Ib and Ic against Vbe, Vce = {GUMMEL_VCE_V:g} V",
                "VVbe b 0 0",
                f"VVce c 0 {GUMMEL_VCE_V:g}",
                f"QQ1 c b 0 {TRANSISTOR_MODEL_NAME}",
                *_transistor_model_lines(model),
                f".options gmin={GMIN_S:g}",
                f".dc VVbe {GUMMEL_VBE_START_V:g} {GUMMEL_VBE_STOP_V:g} {GUMMEL_VBE_STEP_V:g}",
                ".end",
            ]
        )
        + "\n"
    )


DECKS = {"q-iv-output": output_deck, "q-iv-gummel": gummel_deck}


def export_iv(api, load_raw, root: str) -> None:
    """In the ltspice MCP server's run_code: run both decks and write data/ltspice/q-iv-*.csv.

    q-iv-output.csv: ib_uA, vce_V, ic_A (one row per point of every base current).
    q-iv-gummel.csv: vbe_V, ib_A, ic_A.
    """
    decks = [{"path": f"{root}/spice/{name}.cir", "id": name} for name in DECKS]
    job = api.run_experiments(circuits=decks)
    if job.get("outcome") != "complete" or job.get("failures"):
        raise RuntimeError(f"LTspice did not finish every deck: {job.get('failures')}")
    for run in job["runs"]["items"]:
        raw = load_raw(job_id=job["job_id"], run_index=run["run_index"])
        name = run["circuit"]
        out = Path(root, "data", "ltspice", f"{name}.csv")
        if name == "q-iv-output":
            rows = ["ib_uA,vce_V,ic_A"]
            for step, ua in enumerate(BASE_CURRENTS_UA):
                vces = raw.trace("VVce", step=step)
                ics = raw.trace("Ic(QQ1)", step=step)
                rows += [f"{ua},{float(v)!r},{float(i)!r}" for v, i in zip(vces, ics, strict=True)]
        else:
            vbes, ibs, ics = (raw.trace(t) for t in ("VVbe", "Ib(QQ1)", "Ic(QQ1)"))
            rows = ["vbe_V,ib_A,ic_A"] + [
                f"{float(v)!r},{float(b)!r},{float(c)!r}"
                for v, b, c in zip(vbes, ibs, ics, strict=True)
            ]
        out.write_text("\n".join(rows) + "\n")


def read_output_data() -> dict[int, list[tuple[float, float]]]:
    """LTspice's output characteristics: base current (µA) -> [(vce V, collector current A)]."""
    curves: dict[int, list[tuple[float, float]]] = {}
    with (DATA_DIR / "q-iv-output.csv").open() as f:
        for row in csv.DictReader(f):
            curves.setdefault(int(row["ib_uA"]), []).append(
                (float(row["vce_V"]), float(row["ic_A"]))
            )
    return curves


def read_gummel_data() -> list[tuple[float, float, float]]:
    """LTspice's Gummel plot: [(vbe V, base current A, collector current A)]."""
    with (DATA_DIR / "q-iv-gummel.csv").open() as f:
        return [
            (float(row["vbe_V"]), float(row["ib_A"]), float(row["ic_A"]))
            for row in csv.DictReader(f)
        ]


def _write_lines(path: Path, blocks: dict[str, list[tuple[float, float]]]) -> None:
    text = []
    for key, points in blocks.items():
        text.append(f"  {key}:")
        text += [f"    - {x:.4g} {y:.4g}" for x, y in points]
    path.write_text("\n".join(text) + "\n")


def _write_csv(path: Path, header: str, rows: list[str]) -> None:
    note = "# LTspice's DC sweep (data/ltspice/), written by experiments/transistor_iv.py\n"
    path.write_text(note + header + "\n" + "\n".join(rows) + "\n")


def _on_line(vce: float) -> bool:
    """Every point below 1 V, where the curves bend; every 0.25 V above."""
    return vce < 1.0 - 1e-9 or _on_grid(vce, 0.25)


def _on_circle(vce: float) -> bool:
    """0.1, 0.2 and 0.3 V in the bend, then every 0.5 V."""
    return any(abs(vce - v) < 1e-9 for v in (0.1, 0.2, 0.3)) or _on_grid(vce, 0.5)


def _on_grid(value: float, step: float) -> bool:
    return abs(value / step - round(value / step)) < 1e-6


GUMMEL_LINE_EVERY, GUMMEL_CIRCLE_EVERY = 2, 5  # 10 mV and 25 mV of Vbe
GAIN_FROM_A = 1e-6  # below 1 µA the gain is flat at BF (1 + Vce / VAF)


def write_graph_files() -> list[str]:
    written = []
    curves = output_curves()
    _write_lines(
        DOCS_DIR / "13-transistor-iv-output.txt",
        {f"Ib={ua}µA mA": [p for p in points if _on_line(p[0])] for ua, points in curves.items()},
    )
    gummel = gummel_curves()[::GUMMEL_LINE_EVERY]
    _write_lines(
        DOCS_DIR / "13-transistor-iv-gummel.txt",
        {"Ic A": [(v, ic) for v, _, ic in gummel], "Ib A": [(v, ib) for v, ib, _ in gummel]},
    )
    _write_lines(
        DOCS_DIR / "13-transistor-iv-gain.txt",
        {"電流増幅率 倍": [(1e3 * ic, ic / ib) for _, ib, ic in gummel if ic > GAIN_FROM_A]},
    )
    written += ["output.txt", "gummel.txt", "gain.txt"]
    if (DATA_DIR / "q-iv-output.csv").exists():
        measured = read_output_data()
        rows = [
            ",".join([f"{vce:.4g}"] + [f"{1e3 * measured[ua][n][1]:.4g}" for ua in curves])
            for n, (vce, _) in enumerate(measured[BASE_CURRENTS_UA[0]])
            if _on_circle(vce)
        ]
        header = "Vce (V)," + ",".join(f"Ib={ua}µA (mA)" for ua in curves)
        _write_csv(DOCS_DIR / "13-transistor-iv-output.csv", header, rows)
        written.append("output.csv")
    if (DATA_DIR / "q-iv-gummel.csv").exists():
        measured_g = read_gummel_data()[::GUMMEL_CIRCLE_EVERY]
        _write_csv(
            DOCS_DIR / "13-transistor-iv-gummel.csv",
            "Vbe (V),Ic (A),Ib (A)",
            [f"{v:.4g},{ic:.4g},{ib:.4g}" for v, ib, ic in measured_g],
        )
        _write_csv(
            DOCS_DIR / "13-transistor-iv-gain.csv",
            "Ic (mA),電流増幅率 (倍)",
            [f"{1e3 * ic:.4g},{ic / ib:.4g}" for _, ib, ic in measured_g if ic > GAIN_FROM_A],
        )
        written += ["gummel.csv", "gain.csv"]
    return written


def main() -> None:
    for name, make in DECKS.items():
        (SPICE_DIR / f"{name}.cir").write_text(make())
        print(f"wrote spice/{name}.cir")
    for name in write_graph_files():
        print(f"wrote docs/13-transistor-iv-{name}")


if __name__ == "__main__":
    main()
