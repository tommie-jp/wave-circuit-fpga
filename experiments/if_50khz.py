"""Would a 50 kHz IF let the IF stage run in real time? Tables of docs/08.

1. The antenna tank of SUPERHET: how much of the image (694 kHz, next to NHK Radio 2
   at 693 kHz) gets through, compared with 594 kHz and with the 455 kHz IF's image.
2. A second-IF stage at 50 kHz (same shape as SUPERHET's Q2 stage, an RC low-pass
   added after the detector): how fine the step must be, and how many ticks it needs.

Run from the project root:  .venv/bin/python -m experiments.if_50khz
"""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np

from wavesim.bjt import SC1815_GR
from wavesim.float_sim import simulate
from wavesim.netlist import Netlist, Part, Transistor
from wavesim.reference import simulate_mna
from wavesim.signals import STATION_HZ, am_signal

# --- 1. the antenna tank ------------------------------------------------------

FRONT_RATE_HZ = 20e6
FRONT_END_S = 0.3e-3
FRONT_FROM_S = 0.2e-3
BASE_OF_Q1 = 4
FRONT_FREQUENCIES_HZ = (594e3, 603e3, 693e3, 694e3, 1504e3)

# SUPERHET up to Q1's base, without Q1. The supply and the oscillator are 0 V (AC ground).
FRONT_END: Netlist = (
    Part("Vant", "V", 1, 0, 50.0),
    Part("Vlo", "V", 2, 0, 50.0),
    Part("Vcc", "V", 3, 0, 1.0),
    Part("L1", "L", 1, 0, 1e-6),
    Part("C1", "C", 1, 0, 71.8e-9),
    Part("C2", "C", 1, 4, 1e-9),
    Part("C3", "C", 2, 4, 1e-9),
    Part("R1", "R", 3, 4, 47e3),
    Part("R2", "R", 4, 0, 10e3),
)


def base_amplitude(frequency_hz: float) -> float:
    def inputs(n: int) -> tuple[float, float, float]:
        return math.sin(2.0 * math.pi * frequency_hz * n / FRONT_RATE_HZ), 0.0, 0.0

    count = round(FRONT_END_S * FRONT_RATE_HZ) + 1
    v = simulate_mna(FRONT_END, inputs, count, BASE_OF_Q1, FRONT_RATE_HZ)
    return float(np.abs(v[round(FRONT_FROM_S * FRONT_RATE_HZ) :]).max())


def report_front_end() -> None:
    wanted = base_amplitude(STATION_HZ)
    print("antenna tank: Q1 base, relative to 594 kHz")
    for frequency in FRONT_FREQUENCIES_HZ:
        gain = base_amplitude(frequency) / wanted
        print(f"  {frequency / 1e3:6.0f} kHz  {20.0 * math.log10(gain):6.1f} dB")
    print()


# --- 2. the 50 kHz second-IF stage --------------------------------------------

TANK_L = 10e-3
TANK_C = 1e-9
TANK_R = 18e3  # Q about 5.7: bandwidth about 9 kHz
IF_HZ = 1.0 / (2.0 * math.pi * math.sqrt(TANK_L * TANK_C))  # 50.33 kHz
IF_V = 0.03  # Q2's collector swings about 9 Vpp, as in SUPERHET
TONE_HZ = 5e3
DETECTOR, OUT = 7, 8
FINE_RATE_HZ = 16e6
END_S, COMPARE_FROM_S = 6e-3, 4e-3
COMPARE_WINDOW_S = 20e-6
RATES_HZ = (0.5e6, 1e6, 2e6, 4e6, 8e6)
TICK_RATES_HZ = (1e6, 2e6)
TICKS = (16, 24, 32, 48, 64)


def second_if(low_pass: bool = True) -> Netlist:
    stage = (
        Part("Vif", "V", 1, 0, 50.0),
        Part("Vcc", "V", 2, 0, 1.0),
        Part("C6", "C", 1, 3, 1e-9),
        Part("R5", "R", 2, 3, 47e3),
        Part("R6", "R", 3, 0, 10e3),
        Transistor("Q2", collector=4, base=3, emitter=5, model=SC1815_GR),
        Part("R7", "R", 5, 0, 100.0),
        Part("L3", "L", 2, 4, TANK_L),
        Part("C7", "C", 2, 4, TANK_C),
        Part("R8", "R", 2, 4, TANK_R),
        Part("C8", "C", 4, 6, 1e-9),
        Part("D1", "D", 6, 7),
        Part("R9", "R", 6, 0, 100e3),
        Part("C9", "C", 7, 0, 470e-12),
        Part("R10", "R", 7, 0, 100e3),
    )
    if not low_pass:
        return stage
    return (*stage, Part("R11", "R", 7, 8, 22e3), Part("C10", "C", 8, 0, 1.5e-9))


def inputs(rate_hz: float) -> Callable[[int], tuple[float, float]]:
    def at(n: int) -> tuple[float, float]:
        t = n / rate_hz
        return IF_V * am_signal(t, IF_HZ, TONE_HZ), 9.0 * min(t / 50e-6, 1.0)

    return at


def run(rate_hz: float, node: int = OUT, low_pass: bool = True) -> np.ndarray:
    count = round(END_S * rate_hz) + 1
    v = simulate_mna(second_if(low_pass), inputs(rate_hz), count, node, rate_hz)
    return v[round(COMPARE_FROM_S * rate_hz) :]


def amplitudes(v: np.ndarray, rate_hz: float) -> tuple[float, float]:
    """Amplitudes of the 5 kHz tone and of the IF ripple (Hann window)."""
    window = np.hanning(len(v))
    spectrum = np.abs(np.fft.rfft((v - v.mean()) * window)) * 2.0 / window.sum()
    frequencies = np.fft.rfftfreq(len(v), 1.0 / rate_hz)

    def peak(f0: float) -> float:
        k = int(np.argmin(np.abs(frequencies - f0)))
        return float(spectrum[k - 2 : k + 3].max())

    return peak(TONE_HZ), peak(IF_HZ)


def blocks(v: np.ndarray, rate_hz: float) -> np.ndarray:
    k = round(COMPARE_WINDOW_S * rate_hz)
    m = len(v) // k
    return v[: m * k].reshape(m, k).mean(axis=1)


def report_audio(fine: np.ndarray) -> None:
    print(f"second IF: {IF_HZ / 1e3:.2f} kHz, {IF_V} V carrier, 50 % at {TONE_HZ / 1e3:.0f} kHz")
    for label, v in (
        ("detector", run(FINE_RATE_HZ, DETECTOR, low_pass=False)),
        ("after RC", fine),
    ):
        tone, ripple = amplitudes(v, FINE_RATE_HZ)
        print(f"  {label}: tone {tone:.3f} V, IF ripple {ripple:.4f} V ({ripple / tone:.1%})")
    print()


def report_rates(fine: np.ndarray) -> None:
    reference = blocks(fine, FINE_RATE_HZ)
    swing = float(np.ptp(reference))
    print(f"rate      error vs 16 MHz (audio {swing:.3f} Vpp)")
    for rate in RATES_HZ:
        coarse = blocks(run(rate), rate)
        n = min(len(coarse), len(reference))
        error = float(np.abs(coarse[:n] - reference[:n]).max())
        print(f"{rate / 1e6:4.1f} MHz  {error * 1e3:6.1f} mV ({error / swing:.1%})")
    print()


def report_ticks() -> None:
    print("rate     " + "".join(f"{t:>3d} tick  " for t in TICKS) + "(WDF vs same-rate reference)")
    for rate in TICK_RATES_HZ:
        count = round(END_S * rate) + 1
        start = round(COMPARE_FROM_S * rate)
        reference = run(rate)
        cells = []
        for ticks in TICKS:
            wave = simulate(second_if(), inputs(rate), count, ticks, OUT, sample_rate_hz=rate)
            cells.append(f"{np.abs(wave[start:] - reference).max() * 1e3:7.2f} mV")
        print(f"{rate / 1e6:3.0f} MHz " + " ".join(cells))


def main() -> None:
    report_front_end()
    fine = run(FINE_RATE_HZ)
    report_audio(fine)
    report_rates(fine)
    report_ticks()


if __name__ == "__main__":
    main()
