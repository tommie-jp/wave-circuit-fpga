"""Circuits with positive feedback: do the ticks still settle on the right answer?

Run from the project root:  .venv/bin/python -m experiments.feedback_circuits
(about 10 minutes; the transistors are solved one at a time in Python)
"""

from __future__ import annotations

import numpy as np

from wavesim.float_sim import simulate
from wavesim.ltspice import load_waveform, sample_waveform
from wavesim.measure import oscillation_hz, switching_inputs
from wavesim.netlist import ASTABLE, COLPITTS, DEFAULT_SAMPLE_RATE_HZ, SCHMITT
from wavesim.reference import simulate_mna
from wavesim.signals import schmitt_inputs, supply_only

RATE = DEFAULT_SAMPLE_RATE_HZ
SWITCH_LEVEL_V = 4.5
EDGE_GUARD_SAMPLES = 24  # the two simulators switch a few samples apart
LINKS = (("500 ohm", False), ("matched", True))
TICKS = (16, 32, 64, 128, 256)


def schmitt() -> None:
    samples = 2400
    vin = np.array([schmitt_inputs(n)[0] for n in range(samples)])
    ltspice = sample_waveform("schmitt", samples, RATE)
    print("Schmitt trigger. LTspice switches at", _volts(switching_inputs(vin, ltspice, 4.5)))
    calm = np.ones(samples, dtype=bool)
    for k in np.flatnonzero((ltspice[1:] > SWITCH_LEVEL_V) != (ltspice[:-1] > SWITCH_LEVEL_V)):
        calm[max(0, k - EDGE_GUARD_SAMPLES) : k + EDGE_GUARD_SAMPLES + 1] = False
    for label, matched in LINKS:
        for ticks in TICKS:
            out = simulate(
                SCHMITT, schmitt_inputs, samples, ticks, 7, match_transistor_links=matched
            )
            print(
                f"  links {label}  ticks {ticks:3d}  switches at"
                f" {_volts(switching_inputs(vin, out, SWITCH_LEVEL_V))}"
                f"  away from the edges |wave - LTspice| {np.abs(out - ltspice)[calm].max():.1e} V"
            )
    try:
        simulate_mna(SCHMITT, schmitt_inputs, samples, observe_node=7)
        print("  reference (SPICE style): solved")
    except RuntimeError as error:
        print(f"  reference (SPICE style): {error}")


def oscillator(name: str, net, node: int, samples: int) -> None:
    time, voltage = load_waveform(name)
    late = time > time[-1] / 2.0
    grid_hz = 1.0 / (time[1] - time[0])
    print(
        f"{name}. LTspice: {oscillation_hz(voltage[late], grid_hz):.2f} Hz,"
        f" {voltage[late].min():.3f} V to {voltage[late].max():.3f} V"
    )
    try:
        ref = simulate_mna(net, supply_only, samples, observe_node=node)[samples // 2 :]
        print(
            f"  reference at 48 kHz: {oscillation_hz(ref, RATE):.2f} Hz,"
            f" {ref.min():.3f} V to {ref.max():.3f} V"
        )
    except RuntimeError as error:
        print(f"  reference (SPICE style): {error}")
    for label, matched in LINKS:
        for ticks in TICKS:
            out = simulate(net, supply_only, samples, ticks, node, match_transistor_links=matched)
            out = out[samples // 2 :]
            print(
                f"  links {label}  ticks {ticks:3d}  {oscillation_hz(out, RATE):7.2f} Hz,"
                f" {out.min():6.3f} V to {out.max():.3f} V"
            )


def _volts(values: list[float]) -> str:
    return "[" + ", ".join(f"{value:.3f}" for value in values) + "] V"


def main() -> None:
    schmitt()
    oscillator("astable", ASTABLE, 2, 4800)
    oscillator("colpitts", COLPITTS, 3, 4800)


if __name__ == "__main__":
    main()
