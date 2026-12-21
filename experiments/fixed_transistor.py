"""The integer transistor (wavesim/fixed_bjt.py) in the integer model, against the
floating-point model and the reference.

Prints five tables for docs/13, stage 6:

1. one transistor driven from outside: distance to the reference by ticks, with at most
   1 and at most 16 Newton steps per tick,
2. the common emitter's error, divided by its gain (the error at the input),
3. the circuits with positive feedback: frequency or switching inputs, the bits the
   waves use, and how many Newton steps the ticks took,
4. the CE amplifier of docs/02 with wider words and coefficients,
5. the widest intermediate value of the transistors.

Run from the project root:  .venv/bin/python -m experiments.fixed_transistor  (about 3 min)
"""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np

from wavesim.fixed_sim import FixedFormat, FixedResult, simulate_fixed
from wavesim.float_sim import simulate
from wavesim.links import part_links
from wavesim.measure import oscillation_hz, switching_inputs
from wavesim.netlist import (
    ASTABLE,
    CE_AMPLIFIER,
    COLPITTS,
    COMMON_EMITTER,
    DEFAULT_SAMPLE_RATE_HZ,
    EMITTER_FOLLOWER,
    SCHMITT,
)
from wavesim.reference import simulate_mna
from wavesim.signals import amplifier_inputs, schmitt_inputs, supply_only, transistor_inputs

RATE = DEFAULT_SAMPLE_RATE_HZ
LSB_V = 2.0**-20
SAMPLES = 241  # the 5 ms triangle of transistor_inputs
TICKS = (16, 32, 64, 128)
STEP_CAPS = (1, 16)
MATCHED = {"match_transistor_links": True}
EMITTER_100 = {**MATCHED, "grounded_emitter_ohm": 100.0}
DIFFERENCE = FixedFormat(net_form="difference")
ONE_TRANSISTOR = (
    ("emitter follower, 500 Ohm", EMITTER_FOLLOWER, {}),
    ("emitter follower, matched", EMITTER_FOLLOWER, MATCHED),
    ("common emitter, matched + emitter 100", COMMON_EMITTER, EMITTER_100),
)
FEEDBACK_SAMPLES = 2400
SCHMITT_LEVEL_V = 6.0


def _float(net, signal, samples: int, ticks: int, node: int, options: Mapping) -> np.ndarray:
    """The floating-point model on the links the integer model uses."""
    links = part_links(net, RATE, DIFFERENCE.capacitor_link_scale)
    return simulate(net, signal, samples, ticks, node, link_ohm=links, **options)


def one_transistor() -> None:
    print("1. One transistor: max |model - reference| in mV over the 5 ms triangle")
    print(f"{'circuit':40s} {'model':>14s} " + " ".join(f"{t:>8d}" for t in TICKS))
    for name, net, options in ONE_TRANSISTOR:
        reference = simulate_mna(net, transistor_inputs, SAMPLES, 3)
        rows = {"float": [], **{f"integer, <= {cap}": [] for cap in STEP_CAPS}}
        for ticks in TICKS:
            wave = _float(net, transistor_inputs, SAMPLES, ticks, 3, options)
            rows["float"].append(np.abs(wave - reference).max())
            for cap in STEP_CAPS:
                fixed = simulate_fixed(
                    net,
                    transistor_inputs,
                    SAMPLES,
                    ticks,
                    3,
                    DIFFERENCE,
                    newton_steps=cap,
                    **options,
                )
                rows[f"integer, <= {cap}"].append(np.abs(fixed.output - reference).max())
        for model, values in rows.items():
            cells = " ".join(f"{1e3 * v:8.4f}" for v in values)
            print(f"{name:40s} {model:>14s} {cells}")
    print()


def input_referred() -> None:
    print("2. Common emitter, 128 ticks: integer - float, and the same divided by the gain")
    reference = simulate_mna(COMMON_EMITTER, transistor_inputs, SAMPLES, 3)

    def nudged(n: int) -> tuple[float, float]:
        signal, supply = transistor_inputs(n)
        return signal + 1e-6, supply

    gain = (simulate_mna(COMMON_EMITTER, nudged, SAMPLES, 3) - reference) / 1e-6
    wave = _float(COMMON_EMITTER, transistor_inputs, SAMPLES, 128, 3, EMITTER_100)
    fixed = simulate_fixed(
        COMMON_EMITTER, transistor_inputs, SAMPLES, 128, 3, DIFFERENCE, **EMITTER_100
    )
    error = (fixed.output - wave) / LSB_V
    steep = np.abs(gain) > 1.0
    print(f"  largest gain {np.abs(gain).max():.1f}")
    print(f"  max |integer - float| {np.abs(error).max():.1f} LSB at the output")
    print(
        f"  where |gain| > 1: max {np.abs(error[steep] / gain[steep]).max():.1f} LSB at the input"
    )
    print(f"  where |gain| <= 1: max {np.abs(error[~steep]).max():.1f} LSB")
    print()


def _steps(result: FixedResult, cap: int) -> str:
    total = sum(result.newton_steps.values())
    few = sum(count for taken, count in result.newton_steps.items() if taken <= 3)
    most = max(result.newton_steps)
    capped = result.newton_steps.get(cap, 0)
    return f"<=3: {few / total:6.1%}  max {most:2d}  at the cap {capped / total:6.2%}"


def _hz(wave: np.ndarray) -> str:
    try:
        return f"{oscillation_hz(wave[FEEDBACK_SAMPLES // 2 :], RATE):8.2f} Hz"
    except ValueError:
        return "  no oscillation"


def _thresholds(wave: np.ndarray) -> str:
    vin = np.array([schmitt_inputs(n)[0] for n in range(FEEDBACK_SAMPLES)])
    switched = switching_inputs(vin, wave, SCHMITT_LEVEL_V)
    if len(switched) < 2:
        return "  no switching"
    return f"up {max(switched):.3f} V down {min(switched):.3f} V"


def feedback() -> None:
    print("3. Positive feedback: integer model (difference form) and float model, same links")
    cases = (
        ("astable, 128 ticks", ASTABLE, supply_only, 128, 2, _hz),
        ("Colpitts, 64 ticks", COLPITTS, supply_only, 64, 3, _hz),
        ("Schmitt, 32 ticks", SCHMITT, schmitt_inputs, 32, 7, _thresholds),
    )
    for name, net, signal, ticks, node, read in cases:
        wave = _float(net, signal, FEEDBACK_SAMPLES, ticks, node, MATCHED)
        print(f"  {name:20s} float            {read(wave)}")
        for cap in STEP_CAPS:
            fixed = simulate_fixed(
                net, signal, FEEDBACK_SAMPLES, ticks, node, DIFFERENCE, newton_steps=cap, **MATCHED
            )
            print(
                f"  {name:20s} integer, <= {cap:2d}  {read(fixed.output)}"
                f"  bits {fixed.bits_used:4.1f}  steps {_steps(fixed, cap)}"
            )
    print()


def amplifier_words() -> None:
    print("4. CE amplifier (docs/02), 128 ticks: max |integer - float| in mV")
    wave = _float(CE_AMPLIFIER, amplifier_inputs, 289, 128, 4, {})
    for word, frac, coef in ((24, 20, 17), (28, 24, 17), (32, 28, 17), (32, 28, 23)):
        for form in ("sum", "difference"):
            fmt = FixedFormat(word_bits=word, frac_bits=frac, coef_bits=coef, net_form=form)
            fixed = simulate_fixed(CE_AMPLIFIER, amplifier_inputs, 289, 128, 4, fmt)
            error = fixed.output - wave
            print(
                f"  word {word} (fraction {frac}), coefficients {coef}, {form:10s}"
                f" max {1e3 * np.abs(error).max():7.4f}  mean {1e3 * error.mean():+8.4f}"
            )
    print()


def widths() -> None:
    print("5. Widest intermediate of the transistors (bits, sign excluded)")
    cases = (
        ("common emitter", COMMON_EMITTER, transistor_inputs, SAMPLES, 32, 3, EMITTER_100),
        ("astable", ASTABLE, supply_only, FEEDBACK_SAMPLES, 128, 2, MATCHED),
        ("Colpitts", COLPITTS, supply_only, FEEDBACK_SAMPLES, 64, 3, MATCHED),
    )
    for name, net, signal, samples, ticks, node, options in cases:
        fixed = simulate_fixed(net, signal, samples, ticks, node, DIFFERENCE, **options)
        print(f"  {name:15s} {dict(fixed.transistor_bits)}")


if __name__ == "__main__":
    one_transistor()
    input_referred()
    feedback()
    amplifier_words()
    widths()
