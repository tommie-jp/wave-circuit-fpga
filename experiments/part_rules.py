"""Ticks to reach 0.1 % with the plain update and with the tuned per-kind rules.

Prints the table of docs/11. The error is the largest difference from a run with
400 ticks, over the window after the start, divided by that run's peak-to-peak.
Takes about 15 minutes (most of it is the two circuits at 10 MHz).

Run from the project root:  .venv/bin/python -m experiments.part_rules
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from experiments.if_stage import if_stage
from wavesim.float_sim import TUNED_PART_RULES, PartRule, simulate
from wavesim.netlist import (
    CE_AMPLIFIER,
    CLIPPER,
    DETECTOR,
    DOUBLER,
    LC_LOWPASS_5,
    TWIN_T,
    Netlist,
    Part,
)
from wavesim.signals import am_signal, amplifier_inputs, detector_sine, sine_plus_step

RF_RATE_HZ = 10e6
SETTLED_TICKS = 400
LIMIT = 1e-3
TICKS = (4, 6, 8, 10, 12, 16, 20, 24, 32, 48, 64, 96, 128)

ANTENNA: Netlist = (  # tuned to 594 kHz, loosely coupled to the next stage
    Part("Vant", "V", 1, 0, 50.0),
    Part("L1", "L", 1, 0, 1e-6),
    Part("C1", "C", 1, 0, 71.8e-9),
    Part("C2", "C", 1, 2, 1e-9),
    Part("R2", "R", 2, 0, 10e3),
)


def antenna_input(n: int) -> float:
    return am_signal(n / RF_RATE_HZ, 594e3, 5e3)


def if_input(n: int) -> tuple[float, float]:
    """A made-up 0.2 V AM signal at 455 kHz, and the supply rising to 9 V in 50 us."""
    t = n / RF_RATE_HZ
    return 0.2 * am_signal(t, 455e3, 5e3), 9.0 * min(t / 50e-6, 1.0)


@dataclass(frozen=True)
class Case:
    name: str
    net: Netlist
    signal: Callable[[int], float | tuple[float, ...]]
    node: int
    rate_hz: float
    samples: int
    skip: int


CASES = (
    Case("antenna (10 MHz)", ANTENNA, antenna_input, 2, RF_RATE_HZ, 3000, 1000),
    Case("IF stage (10 MHz)", if_stage(1.2034e-9), if_input, 7, RF_RATE_HZ, 3000, 1000),
    Case("CE amplifier", CE_AMPLIFIER, amplifier_inputs, 4, 48e3, 1200, 200),
    Case("diode detector", DETECTOR, detector_sine, 2, 48e3, 1200, 200),
    Case("LC low-pass", LC_LOWPASS_5, sine_plus_step, 3, 48e3, 1200, 200),
    Case("twin-T", TWIN_T, sine_plus_step, 4, 48e3, 1200, 200),
    Case("clipper", CLIPPER, detector_sine, 2, 48e3, 1200, 200),
    Case("voltage doubler", DOUBLER, detector_sine, 3, 48e3, 1200, 200),
)


def ticks_to_limit(case: Case, rules: dict[str, PartRule] | None, settled: np.ndarray) -> str:
    for ticks in TICKS:
        try:
            wave = simulate(
                case.net,
                case.signal,
                case.samples,
                ticks,
                case.node,
                part_rules=rules,
                sample_rate_hz=case.rate_hz,
            )
        except (ValueError, OverflowError, RuntimeError, FloatingPointError):
            return "diverged"
        if not np.isfinite(wave).all():
            return "diverged"
        error = np.abs(wave[case.skip :] - settled[case.skip :]).max() / np.ptp(
            settled[case.skip :]
        )
        if error <= LIMIT:
            return str(ticks)
    return f"> {TICKS[-1]}"


def main() -> None:
    print(f"{'circuit':<20} {'plain':>8} {'tuned':>8}")
    for case in CASES:
        settled = simulate(
            case.net,
            case.signal,
            case.samples,
            SETTLED_TICKS,
            case.node,
            sample_rate_hz=case.rate_hz,
        )
        plain = ticks_to_limit(case, None, settled)
        tuned = ticks_to_limit(case, TUNED_PART_RULES, settled)
        print(f"{case.name:<20} {plain:>8} {tuned:>8}", flush=True)


if __name__ == "__main__":
    main()
