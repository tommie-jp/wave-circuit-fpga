"""Gain and phase of a circuit over the audio band, like the sweep of a VNA.

A ``process`` takes the words of a signal and returns the outputs of a circuit that
starts over: the integer model (:func:`model_processor`) or the board. The figure is a
graph fence of tommie-fence with the measured points in a CSV file beside it.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from wavesim.ac_reference import node_phasors
from wavesim.fixed_sim import FixedFormat, simulate_fixed
from wavesim.measure import sine_phasor
from wavesim.netlist import Netlist

from .sounds import FULL_SCALE, MEASURE_RATE_HZ, tone

# multiples of 10 Hz: a tenth of a second holds a whole number of periods of each
FREQUENCIES = (
    20, 50, 100, 150, 200, 300, 400, 500, 600, 700, 800, 900, 1000, 1100, 1200, 1400,
    1700, 2000, 2500, 3000, 4000, 5000, 7000, 10_000, 14_000, 20_000,
)  # fmt: skip
WINDOW_SECONDS = 0.1  # to settle, and again to measure
FLOOR_DB = -100.0  # a smaller output is under one step of the word: not drawn
Processor = Callable[[np.ndarray], np.ndarray]


@dataclass(frozen=True)
class Point:
    freq_hz: float
    gain: complex  # output / input, times the reference


def model_processor(
    net: Netlist,
    node: int,
    ticks: int,
    rate_hz: int = MEASURE_RATE_HZ,
    fmt: FixedFormat | None = None,
) -> Processor:
    fmt = fmt if fmt is not None else FixedFormat()
    one_volt = 1 << fmt.frac_bits

    def process(words: np.ndarray) -> np.ndarray:
        result = simulate_fixed(
            net,
            lambda n: words[n] / one_volt,
            len(words),
            ticks=ticks,
            observe_node=node,
            fmt=fmt,
            sample_rate_hz=rate_hz,
        )
        if not result.fits_registers(fmt):
            raise ValueError("the signal does not fit the registers: the Verilog would differ")
        return np.round(result.output * one_volt).astype(np.int64)

    return process


def measure(
    process: Processor,
    freqs: Sequence[float] = FREQUENCIES,
    reference: float = 1.0,
    amplitude: int = FULL_SCALE,
    rate_hz: int = MEASURE_RATE_HZ,
) -> list[Point]:
    """One sine a frequency. ``reference`` is 2 for a circuit between equal source and
    load resistances, so that a wire between them reads 0 dB (S21 of a VNA)."""
    window = round(WINDOW_SECONDS * rate_hz)
    points = []
    for freq in freqs:
        words = tone(freq, 2 * window, rate_hz, amplitude)
        output = np.asarray(process(words))[window:]
        phasor = sine_phasor(output / amplitude, freq, rate_hz)
        points.append(Point(float(freq), reference * phasor))
    return points


def theory(
    net: Netlist,
    node: int,
    freqs: Sequence[float],
    reference: float = 2.0,
    rate_hz: int = MEASURE_RATE_HZ,
) -> np.ndarray:
    """What the trapezoidal rule must give: the circuit at the warped frequency."""
    warped = [rate_hz / math.pi * math.tan(math.pi * f / rate_hz) for f in freqs]
    return np.array([reference * node_phasors(net, f)[node] for f in warped])


def _db(gain: np.ndarray) -> np.ndarray:
    return 20.0 * np.log10(np.maximum(np.abs(gain), 1e-12))


def gain_db(points: Sequence[Point]) -> np.ndarray:
    return _db(np.array([p.gain for p in points]))


def phase_deg(points: Sequence[Point]) -> np.ndarray:
    """Unwrapped from the lowest frequency up."""
    return np.degrees(np.unwrap(np.angle([p.gain for p in points])))


def write_figure(
    directory: Path,
    stem: str,
    title: str,
    points: Sequence[Point],
    label: str,
    expected: tuple[np.ndarray, np.ndarray] | None = None,
) -> Path:
    """``stem``.md (the fence) and ``stem``.csv (the measured points). ``expected`` is
    (frequencies, gains) of the theory, drawn as lines. Returns the Markdown file."""
    rows = [
        (p.freq_hz, g, a)
        for p, g, a in zip(points, gain_db(points), phase_deg(points), strict=True)
        if g >= FLOOR_DB
    ]
    directory.mkdir(parents=True, exist_ok=True)
    header = f"周波数 (Hz),{label} (dB),{label} (deg)\n"
    body = "".join(f"{f:g},{g:.3f},{a:.2f}\n" for f, g, a in rows)
    (directory / f"{stem}.csv").write_text(header + body, encoding="utf-8")

    lines = []
    note = f"○ は{label}。{FLOOR_DB:g} dB より小さい点は省いた。"
    if expected is not None:
        note = "線は理論 (台形則)、" + note
        freqs, gains = expected
        angles = np.degrees(np.unwrap(np.angle(gains)))
        db = _db(gains)
        lines += ["lines:", "  利得 dB:"]
        lines += [f"    - {f:g} {g:.3f}" for f, g in zip(freqs, db, strict=True) if g >= FLOOR_DB]
        lines += ["  位相 deg:"]
        lines += [f"    - {f:g} {a:.2f}" for f, a in zip(freqs, angles, strict=True)]
    fence = [
        "```graph",
        "# グラフ (tommie-fence の graph フェンス)",
        f"title: {title}",
        f"x: 周波数 Hz log {points[0].freq_hz:g}..{points[-1].freq_hz:g}",
        "y:",
        "  - 利得 dB",
        "  - 位相 deg",
        *lines,
        f"data: {stem}.csv {label}",
        "notes:",
        "  - mark 1k",
        f"  - text below: {note}",
        "```",
        "",
    ]
    page = directory / f"{stem}.md"
    page.write_text("\n".join(fence), encoding="utf-8")
    return page
