"""How many ticks a circuit needs before the waves settle."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .float_sim import WaveNetwork
from .netlist import Netlist

_SETTLED_CHANGE = 1e-15
_CHECK_EVERY = 50
_LOOK_BACK = 25
_RATE_FROM, _RATE_TO = 1e-6, 1e-11


@dataclass(frozen=True)
class TickCount:
    """Ticks needed to bring the node voltages within a relative error, from a cold start."""

    for_1e4: int
    for_24_bits: int
    for_1e12: int
    rate_per_tick: float  # error multiplies by this each tick (nan if it settles at once)


def ticks_needed(
    net: Netlist, seed: int = 1, max_ticks: int = 200_000, **network_options: float | np.ndarray
) -> TickCount:
    """Random capacitor / inductor states, 1 V on the sources, waves start at zero."""
    network = WaveNetwork(net, **network_options)
    rng = np.random.default_rng(seed)
    state = rng.uniform(-1.0, 1.0, network.part_count)
    sources = network.sources(1.0, state)
    errors = _relative_errors(network, sources, max_ticks)

    def first_below(limit: float) -> int:
        above = np.flatnonzero(errors > limit)
        return int(above[-1]) + 2 if above.size else 1

    lo, hi = first_below(_RATE_FROM), first_below(_RATE_TO)
    rate = (errors[hi - 1] / errors[lo - 1]) ** (1.0 / (hi - lo)) if hi > lo else float("nan")
    return TickCount(first_below(1e-4), first_below(2.0**-24), first_below(1e-12), rate)


def _relative_errors(network: WaveNetwork, sources: np.ndarray, max_ticks: int) -> np.ndarray:
    waves = network.zero_waves()
    history: list[np.ndarray] = []
    for k in range(max_ticks):
        result = network.tick(waves, sources)
        waves = result.waves
        history.append(result.node_voltages)
        settled = (
            k > _CHECK_EVERY
            and k % _CHECK_EVERY == 0
            and np.abs(history[-1] - history[-1 - _LOOK_BACK]).max() < _SETTLED_CHANGE
        )
        if settled:
            break
    else:
        raise RuntimeError(f"waves did not settle within {max_ticks} ticks")
    trace = np.array(history)
    final = trace[-1]
    return np.abs(trace - final).max(axis=1) / max(float(np.abs(final).max()), 1e-30)
