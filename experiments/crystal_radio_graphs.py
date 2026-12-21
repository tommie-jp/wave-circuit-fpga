"""Write what the graphs of the crystal radio in docs/13 plot: spectra and two curves.

- docs/13-crystal-radio-spectrum-in.txt   spectrum of the input, as the points of a line
- docs/13-crystal-radio-spectrum-out.txt  spectrum of the detector's output, likewise
- docs/13-crystal-radio-tuning.csv        tank voltage against the carrier's frequency
- docs/13-crystal-radio-detector.csv      detector output against the carrier's amplitude

The two .txt files hold "- x y" lines to paste under ``lines:`` in the graph fences of the
memo (a graph fence joins the points of a line, and draws a CSV as separate circles).
The spectrum of the input is taken from 10 ms of the input itself with a Hann window
(bins 100 Hz apart). The spectrum of the output comes from the wave simulator (floating
point, 32 ticks): the second millisecond of a 2 ms run, which holds whole periods of the
carrier (594 kHz) and of the tone (5 kHz), so it needs no window; its bins are 1 kHz
apart, and for the logarithmic axis the largest bin of each of 300 steps is kept.
Levels are in dBm into 50 Ohm (the RMS voltage read as power into 50 Ohm, the usual
reading of an RF instrument; the detector's real load is 100 kOhm). Levels below
-90 dBm are drawn at -90 dBm.
The two curves take many runs, so they use the trapezoid reference (simulate_mna);
the wave simulator agrees with it to 0.03 mV on this circuit (docs/13).

Run from the project root:  .venv/bin/python -m experiments.crystal_radio_graphs  (about 1 min)
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from wavesim.float_sim import simulate
from wavesim.netlist import CRYSTAL_RADIO, SUPERHET_SAMPLE_RATE_HZ
from wavesim.reference import simulate_mna
from wavesim.signals import crystal_radio_input

DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"
FS = SUPERHET_SAMPLE_RATE_HZ
MILLISECOND = round(1e-3 * FS)  # 20000 samples
TICKS = 32
TANK_NODE, OUTPUT_NODE = 1, 2
FLOOR_DBM = -90.0  # the bottom of the graphs: lower levels are drawn here
REFERENCE_OHM = 50.0  # dBm is the power the voltage would put into this resistance
INPUT_SPAN_KHZ = (580.0, 608.0)
OUTPUT_SPAN_KHZ = (1.0, 5000.0)
OUTPUT_STEPS = 300
TUNING_KHZ = (300, 400, 450, 500, 540, 570, 585, 594, 603, 620, 650, 693, 800, 1000, 1200)
CARRIER_V = (0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 1.0, 1.5, 2.0)
SETTLE = MILLISECOND // 2  # 0.5 ms: ten time constants of the detector's load


def _dbm(peak_volts: np.ndarray | float) -> np.ndarray | float:
    """Power of a sine of this peak amplitude into REFERENCE_OHM, in dB relative to 1 mW."""
    watts = np.maximum(peak_volts, 1e-30) ** 2 / (2.0 * REFERENCE_OHM)
    return 10.0 * np.log10(watts / 1e-3)


def spectrum(samples: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(frequency in Hz, peak amplitude) of every bin above 0 Hz; ``samples`` is periodic."""
    amplitudes = 2.0 * np.abs(np.fft.rfft(samples)) / samples.size
    return np.fft.rfftfreq(samples.size, 1.0 / FS)[1:], amplitudes[1:]


def _write(name: str, header: str, rows: list[str]) -> None:
    path = DOCS_DIR / name
    note = "# computed by experiments/crystal_radio_graphs.py, not measured"
    path.write_text("\n".join([note, header, *rows]) + "\n")
    print(f"wrote {path.relative_to(DOCS_DIR.parent)} ({len(rows)} rows)")


def _points(name: str, freq_khz: np.ndarray, level_dbm: np.ndarray) -> None:
    """Write "- x y" lines for a graph fence."""
    rows = [
        f"    - {f:.4g} {max(db, FLOOR_DBM):.2f}" for f, db in zip(freq_khz, level_dbm, strict=True)
    ]
    path = DOCS_DIR / name
    path.write_text("\n".join(rows) + "\n")
    print(f"wrote {path.relative_to(DOCS_DIR.parent)} ({len(rows)} points)")


def write_input_spectrum() -> None:
    """10 ms of the input, Hann window: the carrier and its two sidebands."""
    count = 10 * MILLISECOND
    source = np.array([crystal_radio_input(n) for n in range(count)])
    window = np.hanning(count + 1)[:-1]
    amplitudes = 2.0 * np.abs(np.fft.rfft(source * window)) / window.sum()
    freq_khz = np.fft.rfftfreq(count, 1.0 / FS) / 1e3
    shown = (freq_khz >= INPUT_SPAN_KHZ[0]) & (freq_khz <= INPUT_SPAN_KHZ[1])
    _points("13-crystal-radio-spectrum-in.txt", freq_khz[shown], _dbm(amplitudes[shown]))


def write_output_spectrum() -> None:
    """The second millisecond of the wave simulator's output; the largest bin of each step."""
    count = 2 * MILLISECOND
    output = simulate(
        CRYSTAL_RADIO, crystal_radio_input, count, TICKS, OUTPUT_NODE, sample_rate_hz=FS
    )
    freq_hz, amplitude = spectrum(output[MILLISECOND:])
    freq_khz, level = freq_hz / 1e3, _dbm(amplitude)
    edges = np.geomspace(OUTPUT_SPAN_KHZ[0] * 0.999, OUTPUT_SPAN_KHZ[1] * 1.001, OUTPUT_STEPS + 1)
    kept = []
    for low, high in zip(edges, edges[1:], strict=False):
        inside = np.flatnonzero((freq_khz >= low) & (freq_khz < high))
        if inside.size:
            kept.append(inside[np.argmax(level[inside])])
    _points("13-crystal-radio-spectrum-out.txt", freq_khz[kept], level[kept])
    for khz in (5, 10, 594, 1188):
        print(f"  {khz} kHz: {level[khz - 1]:.2f} dBm")
    print(f"mean of the output (0 Hz): {output[MILLISECOND:].mean():.3f} V")


def _carrier(freq_hz: float, volts: float):
    return lambda n: volts * math.sin(2.0 * math.pi * freq_hz * n / FS)


def write_tuning() -> None:
    """Peak of the tank voltage for a 0.1 V carrier: too small to turn the diode on."""
    volts = 0.1
    rows = []
    for khz in TUNING_KHZ:
        tank = simulate_mna(
            CRYSTAL_RADIO, _carrier(khz * 1e3, volts), MILLISECOND, TANK_NODE, sample_rate_hz=FS
        )
        gain_db = 20.0 * math.log10(float(np.abs(tank[SETTLE:]).max()) / volts)
        rows.append(f"{khz},{gain_db:.2f}")
    _write("13-crystal-radio-tuning.csv", "周波数 (kHz),同調回路 (dB)", rows)


def write_detector() -> None:
    """Mean of the output for an unmodulated carrier at 594 kHz."""
    rows = []
    for volts in CARRIER_V:
        output = simulate_mna(
            CRYSTAL_RADIO, _carrier(594e3, volts), MILLISECOND, OUTPUT_NODE, sample_rate_hz=FS
        )
        rows.append(f"{volts:g},{float(output[SETTLE:].mean()):.4f}")
    _write("13-crystal-radio-detector.csv", "搬送波 (V),検波の出力 (V)", rows)


def main() -> None:
    write_input_spectrum()
    write_output_spectrum()
    write_tuning()
    write_detector()


if __name__ == "__main__":
    main()
