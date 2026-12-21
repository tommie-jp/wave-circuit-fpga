"""Do the 17-bit net coefficients hold, and does the "difference" net form mend them?

A net weighs its pins by their link conductances. When a net has a small link and a
large one (a capacitor at a fine time step next to a 100 kOhm resistor), the small
weight keeps few of its 17 bits and the integer model drifts from the floating-point one.
A fine time step also asks for more fraction bits in the words: a capacitor then changes
by little per sample, and the rounding of every sample adds up in its state.

Prints, for every circuit, the smallest weight and the largest distance between the
integer and the floating-point model (same links, same ticks, in LSB of 2**-20 V) for:
the sum form with 17, 20 and 23 coefficient bits, the difference form with 17, and the
last two again with 28-bit words of 24 fraction bits.

Run from the project root:  .venv/bin/python -m experiments.coefficient_bits  (about 3 min)
"""

from __future__ import annotations

import numpy as np

from wavesim.fixed_sim import FixedFormat, simulate_fixed
from wavesim.float_sim import InputSignal, WaveNetwork, simulate
from wavesim.links import part_links
from wavesim.netlist import (
    BRIDGE,
    CRYSTAL_RADIO,
    DEFAULT_SAMPLE_RATE_HZ,
    DETECTOR,
    DOUBLER,
    LC_LOWPASS_5,
    RC_LADDER_3,
    RINGING_BRIDGE,
    SUPERHET_SAMPLE_RATE_HZ,
    TWIN_T,
    Netlist,
)
from wavesim.signals import crystal_radio_input, detector_sine, sine_plus_step

LSB_V = 2.0**-20
# 28-bit words with 24 fraction bits; the diode table keeps its range and its step in volts
WIDE = {"word_bits": 28, "frac_bits": 24, "diode_seen_bits": 30, "diode_step_bits": 18}
FORMATS = {
    "sum 17": {"coef_bits": 17},
    "sum 20": {"coef_bits": 20},
    "sum 23": {"coef_bits": 23},
    "diff 17": {"coef_bits": 17, "net_form": "difference"},
    "wide, sum 17": {"coef_bits": 17, **WIDE},
    "wide, diff 17": {"coef_bits": 17, "net_form": "difference", **WIDE},
}
FS = DEFAULT_SAMPLE_RATE_HZ
# name, netlist, input, samples, output node, ticks, sample rate, capacitor_link_shift
Circuit = tuple[str, Netlist, InputSignal, int, int, int, float, int]
CIRCUITS: tuple[Circuit, ...] = (
    ("bridge", BRIDGE, sine_plus_step, 400, 2, 32, FS, 0),
    ("ringing bridge", RINGING_BRIDGE, sine_plus_step, 400, 3, 32, FS, 0),
    ("LC low-pass", LC_LOWPASS_5, sine_plus_step, 400, 3, 32, FS, 0),
    ("twin-T", TWIN_T, sine_plus_step, 400, 4, 64, FS, 0),
    ("RC ladder x3, 48 kHz", RC_LADDER_3, sine_plus_step, 400, 4, 32, FS, 0),
    ("RC ladder x3, 192 kHz", RC_LADDER_3, sine_plus_step, 1600, 4, 32, 4 * FS, 0),
    ("RC ladder x3, 768 kHz", RC_LADDER_3, sine_plus_step, 6400, 4, 32, 16 * FS, 0),
    ("detector", DETECTOR, detector_sine, 241, 2, 64, FS, 0),
    ("doubler (fix A)", DOUBLER, detector_sine, 241, 3, 128, FS, 2),
    (
        "crystal radio, 20 MHz",
        CRYSTAL_RADIO,
        crystal_radio_input,
        6000,
        2,
        32,
        SUPERHET_SAMPLE_RATE_HZ,
        0,
    ),
)


def distance_lsb(circuit: Circuit, options: dict) -> float:
    _, net, signal, samples, node, ticks, rate, link_shift = circuit
    fmt = FixedFormat(capacitor_link_shift=link_shift, **options)
    links = part_links(net, rate, fmt.capacitor_link_scale)
    wave = simulate(net, signal, samples, ticks, node, sample_rate_hz=rate, link_ohm=links)
    fixed = simulate_fixed(net, signal, samples, ticks, node, fmt=fmt, sample_rate_hz=rate)
    return float(np.abs(fixed.output - wave).max()) / LSB_V


def smallest_weight(circuit: Circuit) -> float:
    _, net, _, _, _, _, rate, link_shift = circuit
    scale = FixedFormat(capacitor_link_shift=link_shift).capacitor_link_scale
    network = WaveNetwork(net, sample_rate_hz=rate, link_ohm=part_links(net, rate, scale))
    return float(network.net_weights[~network.is_ground].min())


def main() -> None:
    header = "".join(f"{name:>15s}" for name in FORMATS)
    print(f"{'circuit':24s}{'smallest weight':>17s}{header}   (integer - floating point, LSB)")
    for circuit in CIRCUITS:
        row = "".join(f"{distance_lsb(circuit, options):15.1f}" for options in FORMATS.values())
        print(f"{circuit[0]:24s}{smallest_weight(circuit):17.6f}{row}")


if __name__ == "__main__":
    main()
