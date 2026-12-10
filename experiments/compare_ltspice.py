"""Print the wave simulator next to LTspice for the circuits of the memo.

Run from the project root:  .venv/bin/python -m experiments.compare_ltspice
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from wavesim.float_sim import InputSignal, simulate
from wavesim.ltspice import sample_waveform
from wavesim.netlist import (
    BRIDGE,
    CE_AMPLIFIER,
    CLIPPER,
    DEFAULT_SAMPLE_RATE_HZ,
    DETECTOR,
    DOUBLER,
    LC_LOWPASS_5,
    RC_LADDER_3,
    RESISTOR_CHAIN_4,
    RINGING_BRIDGE,
    SUPERHET,
    SUPERHET_SAMPLE_RATE_HZ,
    TWIN_T,
    Netlist,
    node_count,
)
from wavesim.reference import simulate_mna
from wavesim.signals import amplifier_inputs, detector_sine, superhet_inputs, unit_step

DEFAULT_TICKS = (32,)


@dataclass(frozen=True)
class Case:
    """One circuit, the LTspice waveform of the same name, and the samples to print."""

    name: str
    net: Netlist
    signal: InputSignal
    samples: int
    node: int
    rows: tuple[int, ...]
    ticks: tuple[int, ...] = DEFAULT_TICKS
    sample_rate_hz: float = DEFAULT_SAMPLE_RATE_HZ


CASES = (
    Case("bridge", BRIDGE, unit_step, 145, 2, (12, 24, 48, 144)),
    Case("ringing-bridge", RINGING_BRIDGE, unit_step, 289, 3, (16, 48, 96, 192)),
    Case("detector", DETECTOR, detector_sine, 241, 2, (12, 24, 48, 144)),
    Case("rc-ladder-3", RC_LADDER_3, unit_step, 145, node_count(RC_LADDER_3), (12, 24, 48, 96)),
    # No shunt part on the way: the waves settle slowly, so the tick count shows.
    Case(
        "resistor-chain-4",
        RESISTOR_CHAIN_4,
        unit_step,
        49,
        node_count(RESISTOR_CHAIN_4),
        rows=(1, 2, 3, 6),
        ticks=(8, 32, 128),
    ),
    Case("lc-lowpass-5", LC_LOWPASS_5, unit_step, 145, 3, (6, 12, 24, 48)),
    # Two paths meet at the output: 8 ticks are not enough.
    Case("twin-t", TWIN_T, unit_step, 145, 4, (1, 3, 12, 48), ticks=(8, 32)),
    Case("clipper", CLIPPER, detector_sine, 241, 2, (12, 24, 36, 144)),
    # A diode with no pin on ground, next to a series capacitor: 32 ticks are not enough.
    Case("doubler", DOUBLER, detector_sine, 241, 3, (48, 96, 192, 240), ticks=(32, 64, 128)),
    # 2SC1815 amplifier: two sources (signal, supply). 32 ticks fall short only in sample 1.
    Case("ce-amplifier", CE_AMPLIFIER, amplifier_inputs, 289, 4, (24, 48, 96, 288), ticks=(32, 64)),
    # Medium-wave radio with two 2SC1815: 20 MHz instead of 48 kHz, three sources.
    Case(
        "superhet",
        SUPERHET,
        superhet_inputs,
        16001,
        11,
        (2000, 4000, 8000, 16000),
        ticks=(64,),
        sample_rate_hz=SUPERHET_SAMPLE_RATE_HZ,
    ),
)


def report(case: Case, ticks: int) -> None:
    rate = case.sample_rate_hz
    wave = simulate(
        case.net,
        case.signal,
        case.samples,
        ticks=ticks,
        observe_node=case.node,
        sample_rate_hz=rate,
    )
    spice = sample_waveform(case.name, case.samples, rate)
    reference = simulate_mna(
        case.net, case.signal, case.samples, observe_node=case.node, sample_rate_hz=rate
    )
    print(f"== {case.name} (node {case.node}, {ticks} ticks per sample)")
    print(f"   max |wave - LTspice|             = {np.abs(wave - spice).max():.2e} V")
    print(f"   max |wave - trapezoid reference| = {np.abs(wave - reference).max():.2e} V")
    for n in case.rows:
        time_ms = 1e3 * n / rate
        print(f"   t = {time_ms:6.3f} ms   LTspice {spice[n]:.4f} V   wave {wave[n]:.4f} V")


def main() -> None:
    for case in CASES:
        for ticks in case.ticks:
            report(case, ticks)


if __name__ == "__main__":
    main()
