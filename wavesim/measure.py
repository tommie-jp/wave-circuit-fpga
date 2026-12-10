"""Readings taken from a simulated waveform."""

from __future__ import annotations

import numpy as np


def oscillation_hz(samples: np.ndarray, sample_rate_hz: float) -> float:
    """Frequency from the upward crossings of the mid level (straight line between samples)."""
    centred = np.asarray(samples, dtype=float) - (np.max(samples) + np.min(samples)) / 2.0
    before = np.flatnonzero((centred[:-1] < 0.0) & (centred[1:] >= 0.0))
    if before.size < 2:
        raise ValueError("fewer than two upward crossings: not oscillating")
    crossings = before + centred[before] / (centred[before] - centred[before + 1])
    return float(sample_rate_hz * (before.size - 1) / (crossings[-1] - crossings[0]))


def switching_inputs(input_v: np.ndarray, output_v: np.ndarray, level: float) -> list[float]:
    """The input voltage at every sample where the output crosses ``level``."""
    above = np.asarray(output_v) > level
    return [float(input_v[k + 1]) for k in np.flatnonzero(above[1:] != above[:-1])]
