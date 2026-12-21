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
    """Ticks needed from a cold start to come within a relative error of the settled values."""

    for_1e4: int
    for_24_bits: int
    for_1e12: int
    rate_per_tick: float  # error multiplies by this each tick (nan if it settles at once)


def ticks_needed(
    net: Netlist,
    seed: int = 1,
    max_ticks: int = 200_000,
    include_states: bool = True,
    **network_options: float | np.ndarray,
) -> TickCount:
    """Random capacitor / inductor states, 1 V on the sources, waves start at zero.

    Counts until the node voltages and the states that the capacitors and inductors
    carry to the next sample have both settled: this is what a running simulation needs.
    A state can settle a tick or two after the node voltages; with too few ticks the
    output of this sample looks right and the next sample starts from a wrong state.

    ``include_states=False`` watches the node voltages alone. docs/04 and docs/07 count
    this way, and the bound of ``tick_matrix.worst_case_ticks`` is for this count.
    """
    network = WaveNetwork(net, **network_options)
    rng = np.random.default_rng(seed)
    state = rng.uniform(-1.0, 1.0, network.part_count)
    sources = network.sources(1.0, state)
    errors = _relative_errors(network, sources, max_ticks, include_states)

    def first_below(limit: float) -> int:
        above = np.flatnonzero(errors > limit)
        return int(above[-1]) + 2 if above.size else 1

    lo, hi = first_below(_RATE_FROM), first_below(_RATE_TO)
    rate = (errors[hi - 1] / errors[lo - 1]) ** (1.0 / (hi - lo)) if hi > lo else float("nan")
    return TickCount(first_below(1e-4), first_below(2.0**-24), first_below(1e-12), rate)


def _relative_errors(
    network: WaveNetwork, sources: np.ndarray, max_ticks: int, include_states: bool
) -> np.ndarray:
    waves = network.zero_waves()
    history: list[np.ndarray] = []
    for k in range(max_ticks):
        result = network.tick(waves, sources)
        waves = result.waves
        history.append(np.concatenate([result.node_voltages, network.next_state(result)]))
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
    nodes = trace.shape[1] - network.part_count  # the rest of a row is one state per part
    if not include_states:
        return _relative(trace[:, :nodes])
    return np.maximum(_relative(trace[:, :nodes]), _relative(trace[:, nodes:]))


def _relative(trace: np.ndarray) -> np.ndarray:
    """Largest distance to the last row, as a fraction of the largest value in that row."""
    final = trace[-1]
    return np.abs(trace - final).max(axis=1) / max(float(np.abs(final).max()), 1e-30)
