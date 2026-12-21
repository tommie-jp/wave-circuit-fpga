"""Write the crystal radio's input and output as oscilloscope CSV files for docs/13.

The wave simulator (floating point, 32 ticks) runs CRYSTAL_RADIO for 1 ms at 20 MHz.
Two files in the form WaveForms exports, which the scope fences of the memo read:

- docs/13-crystal-radio.csv       the whole 1 ms, every 4th sample (5 MHz)
- docs/13-crystal-radio-zoom.csv  20 us from the crest of the envelope, every sample

Channel 1 is the voltage of the source (the antenna), channel 2 the detector's output.
Time 0 is the left edge of the screen. The zoom starts where the carrier crosses 0 V
upwards, because the scope fence puts that point of its own dashed wave on the trigger.

Run from the project root:  .venv/bin/python -m experiments.crystal_radio_scope  (about 10 s)
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from wavesim.float_sim import simulate
from wavesim.netlist import CRYSTAL_RADIO, SUPERHET_SAMPLE_RATE_HZ
from wavesim.signals import STATION_HZ, crystal_radio_input

DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"
SAMPLES = 20_001  # 1 ms
TICKS = 32
OUTPUT_NODE = 2
WHOLE_EVERY = 4
ZOOM_CARRIER_CYCLE = 267  # this cycle starts at 449.495 us; the envelope's crest is at 450 us
ZOOM_START_S, ZOOM_SPAN_S = ZOOM_CARRIER_CYCLE / STATION_HZ, 20e-6


def waveforms() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(time in seconds, input, output) at every sample."""
    time_s = np.arange(SAMPLES) / SUPERHET_SAMPLE_RATE_HZ
    source = np.array([crystal_radio_input(n) for n in range(SAMPLES)])
    output = simulate(
        CRYSTAL_RADIO,
        crystal_radio_input,
        SAMPLES,
        ticks=TICKS,
        observe_node=OUTPUT_NODE,
        sample_rate_hz=SUPERHET_SAMPLE_RATE_HZ,
    )
    return time_s, source, output


def write_csv(name: str, time_s: np.ndarray, source: np.ndarray, output: np.ndarray) -> Path:
    rate = 1.0 / (time_s[1] - time_s[0])
    lines = [
        "#Digilent WaveForms Oscilloscope Acquisition",
        "#Note: computed by experiments/crystal_radio_scope.py (the wave simulator), not measured",
        f"#Sample rate: {rate:.0f}Hz",
        f"#Samples: {time_s.size}",
        "Time (s),Channel 1 (V),Channel 2 (V)",
    ]
    lines += [f"{t:.6e},{a:.6f},{b:.6f}" for t, a, b in zip(time_s, source, output, strict=True)]
    path = DOCS_DIR / name
    path.write_text("\n".join(lines) + "\n")
    return path


def main() -> None:
    time_s, source, output = waveforms()
    whole = slice(None, None, WHOLE_EVERY)
    start = math.ceil(ZOOM_START_S * SUPERHET_SAMPLE_RATE_HZ)
    zoom = slice(start, start + round(ZOOM_SPAN_S * SUPERHET_SAMPLE_RATE_HZ) + 1)
    for name, part, origin in (
        ("13-crystal-radio.csv", whole, 0.0),
        ("13-crystal-radio-zoom.csv", zoom, ZOOM_START_S),
    ):
        path = write_csv(name, time_s[part] - origin, source[part], output[part])
        print(f"wrote {path.relative_to(DOCS_DIR.parent)} ({time_s[part].size} points)")
    late = time_s > 0.5e-3
    print(f"output after 0.5 ms: {output[late].min():.3f} V to {output[late].max():.3f} V")


if __name__ == "__main__":
    main()
