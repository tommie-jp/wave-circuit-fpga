"""Run only the IF stage of the AM radio (C6 onwards) from samples of Q1's collector.

Prints the tables of docs/05: how fine the step must be, with and without
prewarping the IF tank, and how many ticks one sample needs.

Run from the project root:  .venv/bin/python -m experiments.if_stage
"""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np

from wavesim.bjt import SC1815_GR
from wavesim.float_sim import simulate
from wavesim.netlist import SUPERHET, Netlist, Part, Transistor
from wavesim.reference import simulate_mna
from wavesim.signals import (
    INTERMEDIATE_HZ,
    OSCILLATOR_HZ,
    OSCILLATOR_V,
    STATION_HZ,
    STATION_TONE_HZ,
    STATION_V,
    SUPPLY_RAMP_S,
    SUPPLY_V,
    am_signal,
)

FINE_RATE_HZ = 160e6  # the answer every coarser run is compared with
END_S = 0.6e-3
COMPARE_FROM_S = 0.4e-3  # after the supply and the tanks have settled
AUDIO_WINDOW_S = 10e-6  # averaging removes the IF ripple and leaves the 5 kHz tone
Q1_COLLECTOR, RADIO_OUT = 5, 11
IF_OUT = 7
IF_C = 1.22e-9
IF_L = 100e-6
RATES_HZ = (2.5e6, 5e6, 10e6, 20e6, 40e6)
TICK_RATES_HZ = (10e6, 20e6)
TICKS = (8, 16, 32, 64)


def if_stage(tank_c: float = IF_C) -> Netlist:
    """SUPERHET from C6 on. Vif stands for an ADC replaying Q1's collector (AC part)."""
    return (
        Part("Vif", "V", 1, 0, 50.0),
        Part("Vcc", "V", 2, 0, 1.0),
        Part("C6", "C", 1, 3, 1e-9),
        Part("R5", "R", 2, 3, 47e3),
        Part("R6", "R", 3, 0, 10e3),
        Transistor("Q2", collector=4, base=3, emitter=5, model=SC1815_GR),
        Part("R7", "R", 5, 0, 100.0),
        Part("L3", "L", 2, 4, IF_L),
        Part("C7", "C", 2, 4, tank_c),
        Part("R8", "R", 2, 4, 22e3),
        Part("C8", "C", 4, 6, 1e-9),
        Part("D1", "D", 6, 7),
        Part("R9", "R", 6, 0, 100e3),
        Part("C9", "C", 7, 0, 470e-12),
        Part("R10", "R", 7, 0, 100e3),
    )


def prewarped_c(rate_hz: float) -> float:
    """C of the IF tank chosen so that the trapezoid rule puts its resonance at 455 kHz."""
    w0 = 2.0 * math.pi * INTERMEDIATE_HZ
    warped = 2.0 * rate_hz * math.tan(w0 / (2.0 * rate_hz))
    return IF_C * (w0 / warped) ** 2


def supply(rate_hz: float, count: int) -> np.ndarray:
    t = np.arange(count) / rate_hz
    return SUPPLY_V * np.minimum(t / SUPPLY_RAMP_S, 1.0)


def radio_inputs(rate_hz: float) -> Callable[[int], tuple[float, float, float]]:
    """The inputs of wavesim.signals.superhet_inputs, at any sample rate."""

    def inputs(n: int) -> tuple[float, float, float]:
        t = n / rate_hz
        antenna = STATION_V * am_signal(t, STATION_HZ, STATION_TONE_HZ)
        oscillator = OSCILLATOR_V * math.sin(2.0 * math.pi * OSCILLATOR_HZ * t)
        return antenna, oscillator, SUPPLY_V * min(t / SUPPLY_RAMP_S, 1.0)

    return inputs


def audio(v: np.ndarray, rate_hz: float) -> np.ndarray:
    k = max(1, round(AUDIO_WINDOW_S * rate_hz))
    m = len(v) // k
    return v[: m * k].reshape(m, k).mean(axis=1)


class IfStage:
    """The IF stage driven by Q1's collector, sampled from a 160 MHz run of the whole radio."""

    def __init__(self) -> None:
        count = round(END_S * FINE_RATE_HZ) + 1
        inputs = radio_inputs(FINE_RATE_HZ)
        collector = simulate_mna(SUPERHET, inputs, count, Q1_COLLECTOR, FINE_RATE_HZ)
        self.radio_out = simulate_mna(SUPERHET, inputs, count, RADIO_OUT, FINE_RATE_HZ)
        self.supply = supply(FINE_RATE_HZ, count)
        self.collector_ac = collector - self.supply

    def inputs(self, rate_hz: float) -> Callable[[int], tuple[float, float]]:
        step = round(FINE_RATE_HZ / rate_hz)
        ac, vcc = self.collector_ac[::step], self.supply[::step]
        return lambda n: (float(ac[n]), float(vcc[n]))

    def count(self, rate_hz: float) -> int:
        return len(self.collector_ac[:: round(FINE_RATE_HZ / rate_hz)])

    def reference(self, rate_hz: float, tank_c: float) -> np.ndarray:
        net = if_stage(tank_c)
        return simulate_mna(net, self.inputs(rate_hz), self.count(rate_hz), IF_OUT, rate_hz)

    def wave(self, rate_hz: float, tank_c: float, ticks: int) -> np.ndarray:
        net = if_stage(tank_c)
        count = self.count(rate_hz)
        return simulate(net, self.inputs(rate_hz), count, ticks, IF_OUT, sample_rate_hz=rate_hz)


def report_cut(stage: IfStage, fine: np.ndarray) -> None:
    start = round(COMPARE_FROM_S * FINE_RATE_HZ)
    after = slice(start, None)
    swing = np.ptp(stage.collector_ac[after])
    diff = np.abs(fine[after] - stage.radio_out[after]).max()
    print(f"Q1 collector: {swing:.3f} Vpp of IF")
    print(f"IF stage alone vs whole radio (160 MHz): {diff * 1e3:.1f} mV")
    print(f"audio out: {fine[after].min():.2f} V to {fine[after].max():.2f} V\n")


def report_rates(stage: IfStage, fine: np.ndarray) -> None:
    fine_audio = audio(fine[round(COMPARE_FROM_S * FINE_RATE_HZ) :], FINE_RATE_HZ)
    print("rate      audio error, plain   audio error, prewarped   (vs 160 MHz)")
    for rate in RATES_HZ:
        errors = []
        for tank_c in (IF_C, prewarped_c(rate)):
            v = stage.reference(rate, tank_c)
            coarse = audio(v[round(COMPARE_FROM_S * rate) :], rate)
            n = min(len(coarse), len(fine_audio))
            errors.append(np.abs(coarse[:n] - fine_audio[:n]).max())
        print(f"{rate / 1e6:5.1f} MHz  {errors[0] * 1e3:10.1f} mV  {errors[1] * 1e3:14.1f} mV")
    print()


def report_ticks(stage: IfStage) -> None:
    print(
        "rate      " + "".join(f"{t:>4d} tick   " for t in TICKS) + "(WDF vs same-rate reference)"
    )
    for rate in TICK_RATES_HZ:
        tank_c = prewarped_c(rate)
        ref = stage.reference(rate, tank_c)
        start = round(COMPARE_FROM_S * rate)
        cells = []
        for ticks in TICKS:
            wave = stage.wave(rate, tank_c, ticks)
            cells.append(f"{np.abs(wave[start:] - ref[start:]).max() * 1e3:8.2f} mV")
        print(f"{rate / 1e6:5.1f} MHz " + " ".join(cells))


def main() -> None:
    stage = IfStage()
    fine = stage.reference(FINE_RATE_HZ, IF_C)
    report_cut(stage, fine)
    report_rates(stage, fine)
    report_ticks(stage)


if __name__ == "__main__":
    main()
