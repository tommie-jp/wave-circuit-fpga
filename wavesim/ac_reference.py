"""Frequency-domain reference: the node voltages of a linear netlist for a sine input.

Complex nodal analysis of the analog circuit. Like ``reference.py`` it solves the whole
circuit at once and exists only to check answers; it shares no code with the time-domain
simulators, so it checks them from another direction.
"""

from __future__ import annotations

import math

import numpy as np

from .netlist import Netlist, Part, node_count, transistors, two_pin_parts, validate


def node_phasors(net: Netlist, freq_hz: float) -> np.ndarray:
    """Complex voltage of every node (index 0 is ground) with 1 V on every source."""
    validate(net)
    if not freq_hz > 0.0:
        raise ValueError("freq_hz must be positive")
    parts = two_pin_parts(net)
    if transistors(net) or any(part.kind == "D" for part in parts):
        raise ValueError("the frequency-domain reference handles linear parts only")
    omega = 2.0 * math.pi * freq_hz
    nodes = node_count(net) + 1
    matrix = np.zeros((nodes, nodes), complex)
    current = np.zeros(nodes, complex)
    for part in parts:
        y = _admittance(part, omega)
        matrix[part.pos, part.pos] += y
        matrix[part.neg, part.neg] += y
        matrix[part.pos, part.neg] -= y
        matrix[part.neg, part.pos] -= y
        if part.kind == "V":  # 1 V behind its resistance: a current of y into ``pos``
            current[part.pos] += y
            current[part.neg] -= y
    voltages = np.zeros(nodes, complex)
    voltages[1:] = np.linalg.solve(matrix[1:, 1:], current[1:])
    return voltages


def _admittance(part: Part, omega: float) -> complex:
    if part.kind in ("V", "R"):
        return 1.0 / part.value
    if part.kind == "C":
        return 1j * omega * part.value
    return 1.0 / (1j * omega * part.value)
