"""Write the decks LTspice is given, and read the waveforms it produced (data/ltspice/)."""

from __future__ import annotations

import math
from collections.abc import Mapping
from pathlib import Path

import numpy as np

from .bjt import BjtModel
from .diode import DiodeModel
from .float_sim import InputSignal
from .netlist import Netlist, Part, transistors, two_pin_parts, validate

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "ltspice"

DEFAULT_MAX_STEP_S = 1e-6  # fine enough for audio circuits (docs/13)
OUTPUT_NAME = "out"  # the saved trace is V(out)
DIODE_MODEL_NAME = "DX"
TRANSISTOR_MODEL_NAME = "QX"
_LTSPICE_DEFAULT_TEMPERATURE_C = 27.0


def deck(
    net: Netlist,
    input_signal: InputSignal,
    sample_count: int,
    sample_rate_hz: float,
    output_node: int,
    title: str,
    max_step_s: float = DEFAULT_MAX_STEP_S,
    diode: DiodeModel | None = None,
    expressions: Mapping[str, str] | None = None,
) -> str:
    """A transient deck of ``net`` for the first ``sample_count`` samples.

    The rules every deck follows, so that LTspice and the simulators see the same thing:
    every source gets the samples of the input joined by straight lines (PWL), starting
    from sample 0; inductors have no series resistance; diodes are the bare Shockley
    equation of ``diode`` (no series resistance, no capacitance); transistors are the
    DC part of Gummel-Poon with the parameters of their ``BjtModel``; LTspice may not thin
    the waveform (plotwinsize=0) and may not step further than ``max_step_s``.

    ``expressions`` gives a source its voltage as an LTspice expression of ``time``
    instead of the samples (name of the part -> expression). Use it where the samples
    are too coarse to stand for the input, as with a 594 kHz carrier at 20 MHz; the
    caller keeps the expression and ``input_signal`` the same.
    """
    validate(net)
    parts = two_pin_parts(net)
    models = {q.model for q in transistors(net)}
    if len(models) > 1:
        raise ValueError("the deck writer handles one transistor model per circuit")
    if sample_count < 2:
        raise ValueError("sample_count must be 2 or more")
    sources = [part for part in parts if part.kind == "V"]
    samples = [input_signal(n) for n in range(sample_count)]
    expressions = dict(expressions or {})
    unknown = set(expressions) - {part.name for part in sources}
    if unknown:
        raise ValueError(f"expressions for parts that are not sources: {sorted(unknown)}")
    lines = [f"* {title}"]
    for part in parts:
        lines += _part_lines(
            part,
            _source_samples(samples, sources, part),
            sample_rate_hz,
            output_node,
            expressions.get(part.name),
        )
    stop_s = (sample_count - 1) / sample_rate_hz
    for q in transistors(net):
        pins = " ".join(_node_name(pin, output_node) for pin in (q.collector, q.base, q.emitter))
        lines.append(f"Q{q.name} {pins} {TRANSISTOR_MODEL_NAME}")
    for model in models:
        lines += _transistor_model_lines(model)
    if any(part.kind == "D" for part in parts):
        lines += _diode_model_lines(diode if diode is not None else DiodeModel())
    lines += [".options plotwinsize=0", f".tran 0 {stop_s:.9g} 0 {max_step_s:.9g}", ".end"]
    return "\n".join(lines) + "\n"


def _node_name(number: int, output_node: int) -> str:
    if number == 0:
        return "0"
    return OUTPUT_NAME if number == output_node else f"n{number}"


def _transistor_model_lines(model: BjtModel) -> list[str]:
    values = [
        f"Is={model.saturation_current:.9g}",
        f"Bf={model.forward_beta:.9g}",
        f"Br={model.reverse_beta:.9g}",
    ]
    if math.isfinite(model.forward_early_v):
        values.append(f"Vaf={model.forward_early_v:.9g}")
    if math.isfinite(model.forward_knee_current):
        values.append(f"Ikf={model.forward_knee_current:.9g}")
    lines = [f".model {TRANSISTOR_MODEL_NAME} NPN({' '.join(values)})"]
    if model.temperature_c != _LTSPICE_DEFAULT_TEMPERATURE_C:
        lines.append(f".temp {model.temperature_c:.9g}")
    return lines


def _diode_model_lines(model: DiodeModel) -> list[str]:
    lines = [
        f".model {DIODE_MODEL_NAME} D(Is={model.saturation_current:.9g} N={model.emission:.9g})"
    ]
    if model.temperature_c != _LTSPICE_DEFAULT_TEMPERATURE_C:
        lines.append(f".temp {model.temperature_c:.9g}")
    return lines


def _source_samples(samples: list, sources: list[Part], part: Part) -> list[float]:
    """The voltage of one source at every sample (one input value may serve every source)."""
    if part.kind != "V":
        return []
    if isinstance(samples[0], float | int):
        return [float(value) for value in samples]
    return [float(value[sources.index(part)]) for value in samples]


def _part_lines(
    part: Part,
    volts: list[float],
    sample_rate_hz: float,
    output_node: int,
    expression: str | None = None,
) -> list[str]:
    pos, neg = _node_name(part.pos, output_node), _node_name(part.neg, output_node)
    if part.kind == "V":  # an ideal source behind its series resistance
        inner = f"{part.name}_src"
        resistor = f"R{part.name} {inner} {pos} {part.value:.9g}"
        if expression is not None:
            return [f"B{part.name} {inner} {neg} V={expression}", resistor]
        points = " ".join(f"{n / sample_rate_hz:.9g} {v:.9g}" for n, v in enumerate(volts))
        return [f"V{part.name} {inner} {neg} PWL({points})", resistor]
    if part.kind == "D":
        return [f"D{part.name} {pos} {neg} {DIODE_MODEL_NAME}"]
    suffix = " Rser=0" if part.kind == "L" else ""
    return [f"{part.kind}{part.name} {pos} {neg} {part.value:.9g}{suffix}"]


def load_waveform(name: str) -> tuple[np.ndarray, np.ndarray]:
    """Return (time in seconds, voltage) from ``data/ltspice/<name>.csv``."""
    path = DATA_DIR / f"{name}.csv"
    if not path.is_file():
        raise FileNotFoundError(f"no LTspice waveform named {name!r} in {DATA_DIR}")
    table = np.loadtxt(path, delimiter=",", skiprows=1)
    if table.ndim != 2 or table.shape[1] != 2:
        raise ValueError(f"{path}: expected two columns (time, voltage)")
    return table[:, 0], table[:, 1]


def sample_waveform(name: str, sample_count: int, sample_rate_hz: float) -> np.ndarray:
    """The LTspice waveform read at t = n / sample_rate_hz (linear interpolation)."""
    time, voltage = load_waveform(name)
    wanted = np.arange(sample_count) / sample_rate_hz
    if wanted[-1] > time[-1]:
        raise ValueError(f"{name}: waveform ends at {time[-1]} s, need {wanted[-1]} s")
    return np.interp(wanted, time, voltage)
