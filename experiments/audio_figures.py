"""The data of the figures of docs/14 (sound through the board over USB).

    python -m experiments.audio_figures waves   # the waveforms, from the integer model
    python -m experiments.audio_figures bode    # gain over the audio band, measured on the board

``waves`` writes docs/14-{clipper,detector,resonator}.csv in the form of a WaveForms scope
export. ``bode`` writes docs/14-bode.csv and docs/14-bode-resonator.csv, and prints the
points of the theory lines for the graph fences. The board gives the same numbers as the
integer model (hwtest/audio.py check).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

from hwtest import bode, circuits, frame, serial_board, sounds
from hwtest.meter import CannotMeasure

DOCS = Path(__file__).resolve().parents[1] / "docs"
RATE = sounds.SPEAKER_RATE_HZ
ONE_VOLT = 1 << 20
FILTERS = {"ローパス": "lc-low-pass-1k", "ハイパス": "lc-high-pass-1k", "ノッチ": "twin-t"}
THEORY_HZ = (20, 50, 100, 200, 300, 500, 700, 850, 1000, 1200, 1400, 1500, 1592, 1700, 1900,
             2200, 3000, 4000, 5000, 7000, 10000, 14000, 20000)  # fmt: skip
RESONATOR_HZ = (20, 100, 300, 500, 700, 850, 950, 980, 990, 995, 1000, 1005, 1010, 1020, 1050,
                1150, 1400, 2000, 3000, 5000, 7000, 10000, 12000, 14000, 17000, 20000)  # fmt: skip


def _write_scope(name: str, seconds: np.ndarray, first: np.ndarray, second: np.ndarray) -> None:
    head = (
        "#Digilent WaveForms Oscilloscope Acquisition\n"
        "#Note: computed by experiments/audio_figures.py (the integer model), not measured\n"
        f"#Sample rate: {RATE}Hz\n#Samples: {len(seconds)}\n"
        "Time (s),Channel 1 (V),Channel 2 (V)\n"
    )
    rows = "".join(
        f"{t:.7f},{a:.4f},{b:.4f}\n" for t, a, b in zip(seconds, first, second, strict=True)
    )
    (DOCS / f"14-{name}.csv").write_text(head + rows, encoding="utf-8")
    print(f"docs/14-{name}.csv  {len(seconds)} samples")


def _wave(name: str, sound: np.ndarray, start: int, count: int) -> None:
    """``count`` samples from ``start`` of the input and the output of a circuit."""
    circuit = circuits.CIRCUITS[name]
    inputs = circuit.input_words(sound[: start + count], RATE)
    outputs = circuits.expected(name, inputs, RATE)
    seconds = (np.arange(count) - count // 2) / RATE  # the middle of the screen is t = 0
    _write_scope(name, seconds, inputs[start:] / ONE_VOLT, outputs[start:] / ONE_VOLT)


def waves() -> None:
    # two periods of 500 Hz once the circuits have settled (the detector takes 80 ms)
    period = round(RATE / 500)
    tone = sounds.tone(500.0, RATE // 5, RATE)
    for name in ("clipper", "detector"):
        _wave(name, tone, 40 * period, 5 * period // 2)
    click = sounds.clicks(1, RATE, gap_seconds=0.1)
    _wave("resonator", click, round(sounds.CLICK_LEAD_SECONDS * RATE) - 100, RATE // 20 + 100)


def _measure(name: str) -> list[bode.Point]:
    circuit = circuits.CIRCUITS[name]
    with serial_board.open_board(circuits.verilog(name, sounds.MEASURE_RATE_HZ)) as (link, build):
        print(f"# {name}: build {build:08x}")
        return bode.measure(
            lambda words: frame.process(link, words, build),
            reference=circuit.reference,
            amplitude=round(sounds.FULL_SCALE * circuit.drive),
        )


def _write_graph(stem: str, curves: dict[str, str], theory_hz: tuple[int, ...]) -> None:
    measured = {label: _measure(name) for label, name in curves.items()}
    freqs = [p.freq_hz for p in next(iter(measured.values()))]
    header = "周波数 (Hz)," + ",".join(f"{label} (dB)" for label in measured) + "\n"
    gains = [bode.gain_db(points) for points in measured.values()]
    rows = "".join(
        f"{f:g}," + ",".join(f"{g[k]:.3f}" for g in gains) + "\n" for k, f in enumerate(freqs)
    )
    (DOCS / f"{stem}.csv").write_text(header + rows, encoding="utf-8")
    print(f"docs/{stem}.csv  {len(freqs)} points")
    for label, name in curves.items():
        circuit = circuits.CIRCUITS[name]
        theory = bode.theory(circuit.net, circuit.node, theory_hz, circuit.reference)
        print(f"  {label} dB:")
        for f, g in zip(theory_hz, 20 * np.log10(np.abs(theory)), strict=True):
            print(f"    - {f:g} {max(g, -120.0):.2f}")
    for label, g in zip(measured, gains, strict=True):
        worst = [f"{f:g} Hz {v:+.2f}" for f, v in zip(freqs, g, strict=True) if 400 < f < 2500]
        print(f"# {label} measured: {', '.join(worst)}")


def main(arguments: list[str]) -> int:
    if arguments == ["waves"]:
        waves()
    elif arguments == ["bode"]:
        try:
            _write_graph("14-bode", FILTERS, THEORY_HZ)
            _write_graph("14-bode-resonator", {"共振": "resonator"}, RESONATOR_HZ)
        except CannotMeasure as e:  # 2, not 1: it says nothing about the circuits
            print(f"cannot measure: {e}", file=sys.stderr)
            return 2
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
