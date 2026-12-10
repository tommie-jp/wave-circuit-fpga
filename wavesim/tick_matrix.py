"""One tick of a linear circuit written as a matrix, to study how the ticks settle.

Analysis only: the simulators never build this matrix. It is obtained by sending
one unit wave at a time through ``WaveNetwork.tick``.

With every source at zero, the waves after one tick are ``T @ waves``. Three facts
follow from the parts being passive and the nets being lossless (docs/07):

* measured as power (wave**2 / link resistance), one tick never amplifies: the
  largest singular value of T in those coordinates is 1;
* T has the eigenvalue -1 exactly (parts - nets) times when every pin has a link
  (fewer when ground pins have none). Those waves flip sign every tick, carry no
  current and leave every net at 0 V, so they are hidden;
* every other eigenvalue is inside the unit circle, so the net voltages settle.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .float_sim import WaveNetwork, Waves

_HIDDEN_TOLERANCE = 1e-7
_TWENTY_FOUR_BITS = 2.0**-24


@dataclass(frozen=True)
class TickSpectrum:
    power_gain: float  # largest factor by which one tick can grow the wave power (as amplitude)
    hidden_modes: int  # eigenvalues equal to -1
    visible_rate: float  # largest magnitude among the other eigenvalues


def tick_matrix(network: WaveNetwork) -> np.ndarray:
    """T in power-wave coordinates (wave / sqrt(link resistance)), pins without a link left out."""
    if network.diode_indices or network.transistors:
        raise ValueError("the tick matrix exists only for circuits of linear parts")
    link_r = network.link_r.ravel()
    linked = np.flatnonzero(link_r > 0.0)
    no_sources = np.zeros(network.part_count)
    no_transistors = np.zeros((0, 3))
    matrix = np.zeros((linked.size, linked.size))
    for column, pin in enumerate(linked):
        unit = np.zeros(link_r.size)
        unit[pin] = 1.0
        result = network.tick(Waves(unit.reshape(-1, 2), no_transistors), no_sources)
        matrix[:, column] = result.waves.parts.ravel()[linked]
    scale = np.sqrt(link_r[linked])
    return matrix * scale[None, :] / scale[:, None]


def tick_spectrum(network: WaveNetwork) -> TickSpectrum:
    matrix = tick_matrix(network)
    eigenvalues = np.linalg.eigvals(matrix)
    hidden = np.abs(eigenvalues + 1.0) < _HIDDEN_TOLERANCE
    visible = np.abs(eigenvalues[~hidden])
    return TickSpectrum(
        power_gain=float(np.linalg.norm(matrix, 2)),
        hidden_modes=int(hidden.sum()),
        visible_rate=float(visible.max()) if visible.size else 0.0,
    )


def worst_case_ticks(
    network: WaveNetwork, tolerance: float = _TWENTY_FOUR_BITS, max_ticks: int = 1 << 20
) -> int:
    """Ticks after which every visible error has shrunk below ``tolerance``, whatever the start.

    Unlike the eigenvalues, this also counts the ticks a wave needs to cross the circuit.
    """
    visible = _without_hidden_modes(tick_matrix(network))

    def settled(ticks: int) -> bool:
        return bool(np.linalg.norm(np.linalg.matrix_power(visible, ticks), 2) < tolerance)

    high = 1
    while not settled(high):  # the norm never grows, so the answer can be bracketed
        high *= 2
        if high > max_ticks:
            raise RuntimeError(f"errors did not shrink within {max_ticks} ticks")
    low = high // 2
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (low, middle) if settled(middle) else (middle, high)
    return high


def _without_hidden_modes(matrix: np.ndarray) -> np.ndarray:
    """Remove the hidden modes: T maps their subspace onto itself, orthogonally to the rest."""
    _, singular, rows = np.linalg.svd(matrix + np.eye(len(matrix)))
    hidden = rows[singular < _HIDDEN_TOLERANCE]
    return matrix @ (np.eye(len(matrix)) - hidden.T @ hidden)
