"""How many ticks the crystal radio needs at 20 MHz, and how wide its words get.

The waves carry over from one sample to the next, and at 20 MHz a sample changes
little, so far fewer than 32 ticks may do. Prints, for each tick count, the largest
difference from the reference calculation over 0.5 ms, for the floating-point and
the integer model (default format).

Run from the project root:  .venv/bin/python -m experiments.crystal_radio_ticks
"""

from __future__ import annotations

import numpy as np

from wavesim.fixed_sim import FixedFormat, simulate_fixed
from wavesim.float_sim import simulate
from wavesim.netlist import CRYSTAL_RADIO, SUPERHET_SAMPLE_RATE_HZ
from wavesim.reference import simulate_mna
from wavesim.signals import crystal_radio_input

SAMPLES = 10_000  # 0.5 ms
OUTPUT_NODE = 2
TICK_COUNTS = (2, 3, 4, 5, 8, 16, 32)


def main() -> None:
    fmt = FixedFormat()
    rate = SUPERHET_SAMPLE_RATE_HZ
    reference = simulate_mna(
        CRYSTAL_RADIO,
        crystal_radio_input,
        SAMPLES,
        observe_node=OUTPUT_NODE,
        sample_rate_hz=rate,
    )
    print(f"largest output {reference.max():.3f} V")
    for ticks in TICK_COUNTS:
        try:
            floating = simulate(
                CRYSTAL_RADIO,
                crystal_radio_input,
                SAMPLES,
                ticks=ticks,
                observe_node=OUTPUT_NODE,
                sample_rate_hz=rate,
            )
            floating_text = f"{np.abs(floating - reference).max() * 1e3:9.3f} mV"
        except ValueError as error:  # the diode's equation gives up when the waves run away
            floating_text = f"failed ({error})"
        fixed = simulate_fixed(
            CRYSTAL_RADIO,
            crystal_radio_input,
            SAMPLES,
            ticks=ticks,
            observe_node=OUTPUT_NODE,
            fmt=fmt,
            sample_rate_hz=rate,
        )
        print(
            f"ticks {ticks:2d}: float {floating_text}"
            f"  integer {np.abs(fixed.output - reference).max() * 1e3:9.3f} mV"
            f"  {fixed.bits_used:.1f} bits (waves {fmt.word_bits},"
            f" states {fmt.word_bits + fmt.state_extra_bits};"
            f" fits {fixed.fits_registers(fmt)},"
            f" diode left its table {fixed.diode_left_the_table(fmt)})",
            flush=True,
        )


if __name__ == "__main__":
    main()
