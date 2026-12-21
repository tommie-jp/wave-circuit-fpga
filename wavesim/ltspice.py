"""Write the decks LTspice is given, and read the waveforms it produced (data/ltspice/)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .float_sim import InputSignal
from .netlist import Netlist, Part, transistors, two_pin_parts, validate

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "ltspice"

DEFAULT_MAX_STEP_S = 1e-6  # fine enough for audio circuits (docs/13)
OUTPUT_NAME = "out"  # the saved trace is V(out)


def deck(
    net: Netlist,
    input_signal: InputSignal,
    sample_count: int,
    sample_rate_hz: float,
    output_node: int,
    title: str,
    max_step_s: float = DEFAULT_MAX_STEP_S,
) -> str:
    """A transient deck of ``net`` (R, C, L and sources) for the first ``sample_count`` samples.

    The rules every deck follows, so that LTspice and the simulators see the same thing:
    every source gets the samples of the input joined by straight lines (PWL), starting
    from sample 0; inductors have no series resistance; LTspice may not thin the
    waveform (plotwinsize=0) and may not step further than ``max_step_s``.
    """
    validate(net)
    parts = two_pin_parts(net)
    if transistors(net) or any(part.kind not in "RCLV" for part in parts):
        raise ValueError("the deck writer handles R, C, L and V only")
    if sample_count < 2:
        raise ValueError("sample_count must be 2 or more")
    sources = [part for part in parts if part.kind == "V"]
    samples = [input_signal(n) for n in range(sample_count)]
    lines = [f"* {title}"]
    for part in parts:
        lines += _part_lines(
            part, _source_samples(samples, sources, part), sample_rate_hz, output_node
        )
    stop_s = (sample_count - 1) / sample_rate_hz
    lines += [".options plotwinsize=0", f".tran 0 {stop_s:.9g} 0 {max_step_s:.9g}", ".end"]
    return "\n".join(lines) + "\n"


def _source_samples(samples: list, sources: list[Part], part: Part) -> list[float]:
    """The voltage of one source at every sample (one input value may serve every source)."""
    if part.kind != "V":
        return []
    if isinstance(samples[0], float | int):
        return [float(value) for value in samples]
    return [float(value[sources.index(part)]) for value in samples]


def _part_lines(
    part: Part, volts: list[float], sample_rate_hz: float, output_node: int
) -> list[str]:
    def node(number: int) -> str:
        if number == 0:
            return "0"
        return OUTPUT_NAME if number == output_node else f"n{number}"

    pos, neg = node(part.pos), node(part.neg)
    if part.kind == "V":  # an ideal source behind its series resistance
        inner = f"{part.name}_src"
        points = " ".join(f"{n / sample_rate_hz:.9g} {v:.9g}" for n, v in enumerate(volts))
        return [
            f"V{part.name} {inner} {neg} PWL({points})",
            f"R{part.name} {inner} {pos} {part.value:.9g}",
        ]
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
