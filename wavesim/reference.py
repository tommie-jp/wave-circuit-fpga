"""SPICE-style reference: trapezoidal companion models, nodal analysis, Newton for diodes
and transistors.

This is the method the project does NOT use on the FPGA. It exists only to
check the answers of the wave simulators.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .bjt import limit_junction
from .diode import DiodeModel
from .float_sim import InputSignal, source_voltages
from .netlist import (
    DEFAULT_SAMPLE_RATE_HZ,
    Netlist,
    Part,
    Transistor,
    node_count,
    transistors,
    two_pin_parts,
    validate,
)

_NEWTON_MAX_ITERATIONS = 500
_NEWTON_TOLERANCE_V = 1e-12  # rounding alone leaves about 1e-13 in a saturated transistor


@dataclass(frozen=True)
class _Circuit:
    parts: tuple[Part, ...]
    transistors: tuple[Transistor, ...]
    incidence: np.ndarray  # (nodes without ground, two-pin parts)
    diode: DiodeModel


@dataclass(frozen=True)
class _Solution:
    node_v: np.ndarray  # without ground: node k is at index k - 1
    part_v: np.ndarray
    part_i: np.ndarray
    junctions: np.ndarray  # (transistors, 2): vbe, vbc


def simulate_mna(
    net: Netlist,
    input_signal: InputSignal,
    sample_count: int,
    observe_node: int,
    sample_rate_hz: float = DEFAULT_SAMPLE_RATE_HZ,
    diode: DiodeModel | None = None,
) -> np.ndarray:
    """Voltage of ``observe_node`` at every sample."""
    validate(net)
    parts = two_pin_parts(net)
    circuit = _Circuit(
        parts,
        transistors(net),
        _incidence(parts, node_count(net)),
        diode if diode is not None else DiodeModel(),
    )
    dt = 1.0 / sample_rate_hz
    kinds = np.array([part.kind for part in parts])
    previous = _Solution(
        np.zeros(node_count(net)),
        np.zeros(len(parts)),
        np.zeros(len(parts)),
        np.zeros((len(circuit.transistors), 2)),
    )
    output = np.zeros(sample_count)
    for n in range(sample_count):
        sources = source_voltages(kinds, input_signal(n))
        g_lin, ieq_lin = _linear_companions(parts, dt, sources, previous.part_v, previous.part_i)
        previous = _solve_sample(circuit, g_lin, ieq_lin, previous)
        output[n] = previous.node_v[observe_node - 1]
    return output


def _incidence(parts: tuple[Part, ...], nodes: int) -> np.ndarray:
    matrix = np.zeros((nodes, len(parts)))
    for k, part in enumerate(parts):
        if part.pos:
            matrix[part.pos - 1, k] = 1.0
        if part.neg:
            matrix[part.neg - 1, k] = -1.0
    return matrix


def _linear_companions(
    parts: tuple[Part, ...],
    dt: float,
    sources: np.ndarray,
    prev_v: np.ndarray,
    prev_i: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Each part as ``i = g * v - ieq`` for this sample (diodes are filled in later)."""
    g = np.zeros(len(parts))
    ieq = np.zeros(len(parts))
    for k, part in enumerate(parts):
        if part.kind == "V":
            g[k], ieq[k] = 1.0 / part.value, sources[k] / part.value
        elif part.kind == "R":
            g[k] = 1.0 / part.value
        elif part.kind == "C":
            g[k] = 2.0 * part.value / dt
            ieq[k] = g[k] * prev_v[k] + prev_i[k]
        elif part.kind == "L":
            g[k] = dt / (2.0 * part.value)
            ieq[k] = -(prev_i[k] + g[k] * prev_v[k])
    return g, ieq


def _solve_sample(
    circuit: _Circuit, g_lin: np.ndarray, ieq_lin: np.ndarray, start: _Solution
) -> _Solution:
    model = circuit.diode
    diodes = [k for k, part in enumerate(circuit.parts) if part.kind == "D"]
    nonlinear = bool(diodes) or bool(circuit.transistors)
    guess = start.part_v.copy()
    q_guess = start.junctions.copy()
    for _ in range(_NEWTON_MAX_ITERATIONS):
        g, ieq = g_lin.copy(), ieq_lin.copy()
        for k in diodes:
            current = model.current(guess[k])
            g[k] = (current + model.saturation_current) / model.n_vt
            ieq[k] = g[k] * guess[k] - current
        matrix = circuit.incidence @ np.diag(g) @ circuit.incidence.T
        rhs = circuit.incidence @ ieq
        _stamp_transistors(circuit.transistors, q_guess, matrix, rhs)
        node_v = np.linalg.solve(matrix, rhs)
        part_v = circuit.incidence.T @ node_v
        if not nonlinear:
            return _Solution(node_v, part_v, g * part_v - ieq, q_guess)
        limited = np.array([_limit_junction(part_v[k], guess[k], model.n_vt) for k in diodes])
        q_new = _transistor_junctions(circuit.transistors, node_v, q_guess)
        change = max(
            float(np.max(np.abs(limited - guess[diodes]), initial=0.0)),
            float(np.max(np.abs(q_new - q_guess), initial=0.0)),
        )
        guess = part_v.copy()
        guess[diodes] = limited
        q_guess = q_new
        if change < _NEWTON_TOLERANCE_V:
            part_i = g * part_v - ieq
            part_i[diodes] = [model.current(part_v[k]) for k in diodes]
            return _Solution(node_v, part_v, part_i, q_guess)
    raise RuntimeError("Newton iteration did not converge")


def _stamp_transistors(
    devices: tuple[Transistor, ...], junctions: np.ndarray, matrix: np.ndarray, rhs: np.ndarray
) -> None:
    """Add each transistor, linearised at ``junctions``, to the nodal equations (in place)."""
    for k, device in enumerate(devices):
        vbe0, vbc0 = junctions[k]
        cur = device.model.currents(vbe0, vbc0)
        b, c, e = device.pins
        rows = (
            (b, cur.base, cur.d_base_d_vbe, cur.d_base_d_vbc),
            (c, cur.collector, cur.d_collector_d_vbe, cur.d_collector_d_vbc),
            (
                e,
                -cur.base - cur.collector,
                -cur.d_base_d_vbe - cur.d_collector_d_vbe,
                -cur.d_base_d_vbc - cur.d_collector_d_vbc,
            ),
        )
        # current leaving node x into the pin: i0 + d_be (vb - ve - vbe0) + d_bc (vb - vc - vbc0)
        for node, i0, d_be, d_bc in rows:
            if node == 0:
                continue
            for column, coefficient in ((b, d_be + d_bc), (e, -d_be), (c, -d_bc)):
                if column:
                    matrix[node - 1, column - 1] += coefficient
            rhs[node - 1] -= i0 - d_be * vbe0 - d_bc * vbc0


def _transistor_junctions(
    devices: tuple[Transistor, ...], node_v: np.ndarray, previous: np.ndarray
) -> np.ndarray:
    """vbe and vbc of every transistor from the node voltages, with limited upward steps."""
    voltages = np.concatenate(([0.0], node_v))
    result = np.zeros(previous.shape)
    for k, device in enumerate(devices):
        b, c, e = device.pins
        vt = device.model.vt
        result[k, 0] = limit_junction(voltages[b] - voltages[e], previous[k, 0], vt)
        result[k, 1] = limit_junction(voltages[b] - voltages[c], previous[k, 1], vt)
    return result


def _limit_junction(new_v: float, old_v: float, n_vt: float) -> float:
    """Damp upward steps of a junction voltage so that exp() cannot run away."""
    if new_v <= old_v:
        return new_v
    return old_v + n_vt * math.log1p((new_v - old_v) / n_vt)
