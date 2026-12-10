"""Print the fixed-point model against the floating-point one.

Run from the project root:  .venv/bin/python -m experiments.fixed_point
"""

from __future__ import annotations

import math

import numpy as np

from wavesim.fixed_sim import FixedFormat, simulate_fixed
from wavesim.float_sim import simulate
from wavesim.netlist import BRIDGE, RINGING_BRIDGE
from wavesim.signals import sine_plus_step, unit_step

SAMPLES = 2000
TICKS = 16
FORMATS = (
    FixedFormat(word_bits=16, frac_bits=12),
    FixedFormat(word_bits=24, frac_bits=20),
    FixedFormat(word_bits=32, frac_bits=28),
    FixedFormat(word_bits=32, frac_bits=28, coef_bits=23),
    FixedFormat(word_bits=24, frac_bits=20, rounding="floor"),
)


def main() -> None:
    for name, net, signal, node in (
        ("bridge", BRIDGE, sine_plus_step, 2),
        ("ringing bridge", RINGING_BRIDGE, unit_step, 3),
    ):
        ideal = simulate(net, signal, SAMPLES, ticks=64, observe_node=node)
        print(f"== {name}")
        for fmt in FORMATS:
            fixed = simulate_fixed(net, signal, SAMPLES, ticks=TICKS, observe_node=node, fmt=fmt)
            error = fixed.output - ideal
            snr_db = 20 * math.log10(np.sqrt(np.mean(ideal**2)) / np.sqrt(np.mean(error**2)))
            print(
                f"   word {fmt.word_bits} (frac {fmt.frac_bits})"
                f" coef {fmt.coef_bits + 1:2d} {fmt.rounding:8s}"
                f"   max error {np.abs(error).max():.2e} V   SNR {snr_db:6.1f} dB"
                f"   word used {fixed.bits_used:4.1f} bit"
            )


if __name__ == "__main__":
    main()
