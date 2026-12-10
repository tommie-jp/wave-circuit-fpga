"""Read waveforms that LTspice produced (kept under data/ltspice/)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "ltspice"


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
