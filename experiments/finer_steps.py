"""Run the trapezoid reference at 1, 2, 4 and 8 times 48 kHz and print its distance to LTspice.

If the distance falls by about 4 for every doubling, the difference between the
wave simulator and LTspice is the coarseness of the 48 kHz step (the trapezoid
rule's error goes with the square of the step), not an error of the method.

Run from the project root:  .venv/bin/python -m experiments.finer_steps
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from experiments.compare_ltspice import CASES, Case
from wavesim.float_sim import InputSignal
from wavesim.ltspice import sample_waveform
from wavesim.netlist import DEFAULT_SAMPLE_RATE_HZ
from wavesim.reference import simulate_mna

FACTORS = (1, 2, 4, 8)


def finer(signal: InputSignal, factor: int) -> Callable[[int], float | tuple[float, ...]]:
    """The input at ``factor`` times the rate: the 48 kHz samples joined by straight lines.

    LTspice gets the same straight lines (PWL), so both see the same input.
    """

    def inputs(n: int) -> float | tuple[float, ...]:
        k, part = divmod(n, factor)
        here, after = signal(k), signal(k + 1)
        if isinstance(here, float | int):
            return here + (after - here) * part / factor
        return tuple(a + (b - a) * part / factor for a, b in zip(here, after, strict=True))

    return inputs


def distances(case: Case) -> list[float]:
    result = []
    for factor in FACTORS:
        rate = DEFAULT_SAMPLE_RATE_HZ * factor
        count = (case.samples - 1) * factor + 1
        reference = simulate_mna(
            case.net,
            finer(case.signal, factor),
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
