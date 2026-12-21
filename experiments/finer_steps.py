"""Run the trapezoid reference at 1, 2, 4 and 8 times 48 kHz and print its distance to LTspice.

If the distance falls by about 4 for every doubling, the difference between the
wave simulator and LTspice is the coarseness of the 48 kHz step (the trapezoid
rule's error goes with the square of the step), not an error of the method.

Run from the project root:  .venv/bin/python -m experiments.finer_steps
"""

from __future__ import annotations

import numpy as np

from experiments.compare_ltspice import CASES, Case
from wavesim.ltspice import sample_waveform
from wavesim.netlist import DEFAULT_SAMPLE_RATE_HZ
from wavesim.reference import simulate_mna
from wavesim.signals import oversampled

FACTORS = (1, 2, 4, 8)


def distances(case: Case) -> list[float]:
    result = []
    for factor in FACTORS:
        rate = DEFAULT_SAMPLE_RATE_HZ * factor
        count = (case.samples - 1) * factor + 1
        reference = simulate_mna(
            case.net,
            oversampled(case.signal, factor),
            count,
            observe_node=case.node,
            sample_rate_hz=rate,
        )
        result.append(float(np.abs(reference - sample_waveform(case.name, count, rate)).max()))
    return result


def main() -> None:
    header = "  ".join(f"{48 * f:>4d} kHz" for f in FACTORS)
    print(f"{'circuit':18s}{header}   (max |reference - LTspice|, mV)")
    for case in CASES:
        if case.sample_rate_hz != DEFAULT_SAMPLE_RATE_HZ:
            continue  # the radio is sampled from expressions, not from 48 kHz samples
        row = "  ".join(f"{1e3 * d:8.3f}" for d in distances(case))
        print(f"{case.name:18s}{row}")


if __name__ == "__main__":
    main()
