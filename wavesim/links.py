"""Link resistances chosen from the shape of the circuit instead of one fixed rule.

``adapted_links`` does for a circuit without loops what a classic wave digital filter
does: every part and every net gets one reflection-free pin, the one facing the root.
A wave then crosses the circuit once towards the root and once back, and the ticks
stop changing anything after about twice the depth of the tree.

Only resistances next to each other are combined (a part with what hangs below it),
so no matrix of the whole circuit is involved.
"""

from __future__ import annotations

import numpy as np

from .float_sim import DEFAULT_DIODE_LINK_OHM, DEFAULT_LINK_SCALE
from .netlist import (
    DEFAULT_SAMPLE_RATE_HZ,
    GROUND,
    Netlist,
    node_count,
    port_resistance,
    transistors,
    two_pin_parts,
    validate,
)


def part_links(
    net: Netlist,
    sample_rate_hz: float = DEFAULT_SAMPLE_RATE_HZ,
    ungrounded_capacitor_scale: float = DEFAULT_LINK_SCALE,
) -> np.ndarray:
    """Link resistance of every pin, from what each part knows about itself alone.

    A part gets half of its port resistance on both pins and a diode gets 500 Ohm.
    A capacitor with no pin on ground gets ``ungrounded_capacitor_scale`` times its
    port resistance: between two nets a small capacitor link lets the error bounce
    for many ticks, and 3.5 (docs/13, "fix A") cuts them to about a quarter.
    The result is the ``link_ohm`` of ``WaveNetwork``.
    """
    validate(net)
    if ungrounded_capacitor_scale <= 0.0:
        raise ValueError("ungrounded_capacitor_scale must be positive")
    dt = 1.0 / sample_rate_hz
    links = []
    for part in two_pin_parts(net):
        scale = DEFAULT_LINK_SCALE
        if part.kind == "C" and GROUND not in (part.pos, part.neg):
            scale = ungrounded_capacitor_scale
        link = DEFAULT_DIODE_LINK_OHM if part.kind == "D" else port_resistance(part, dt) * scale
        links.append((link, link))
    return np.array(links)


def adapted_links(
    net: Netlist, root_node: int, sample_rate_hz: float = DEFAULT_SAMPLE_RATE_HZ
) -> np.ndarray:
    """Per-pin link resistances (parts x 2) for ``WaveNetwork(link_ohm=...)``.

    The pin of a part that faces the root gets (port resistance + the link of its
    other pin); the other pin gets the parallel of the links hanging below it.
    Pins on ground get 0 (no link). Raises ValueError if the circuit has a loop
    that does not pass through ground (parts in parallel count as one), or a diode
    or transistor. ``sample_rate_hz`` must be the rate the simulation runs at: the
    port resistance of a capacitor or inductor depends on it.
    """
    validate(net)
    parts = two_pin_parts(net)
    if transistors(net) or any(part.kind == "D" for part in parts):
        raise ValueError("adapted links are defined for linear parts only")
    if not 1 <= root_node <= node_count(net):
        raise ValueError(f"root_node {root_node} is not a node of the netlist")
    dt = 1.0 / sample_rate_hz
    pins_on: dict[int, list[tuple[int, int]]] = {}
    for index, part in enumerate(parts):
        for side, node in enumerate((part.pos, part.neg)):
            if node != GROUND:
                pins_on.setdefault(node, []).append((index, side))
    links = np.zeros((len(parts), 2))
    seen_parts: set[int] = set()
    seen_nodes = {root_node}

    # depth-first from the root; each stack entry is a part and its pin facing the root
    order: list[tuple[int, int]] = []
    stack = list(pins_on[root_node])
    while stack:
        index, side = stack.pop()
        if index in seen_parts:
            raise ValueError(f"{parts[index].name} closes a loop; adapted links need a tree")
        seen_parts.add(index)
        order.append((index, side))
        below = (parts[index].neg, parts[index].pos)[side]
        if below == GROUND:
            continue
        if below in seen_nodes:
            raise ValueError(f"{parts[index].name} closes a loop; adapted links need a tree")
        seen_nodes.add(below)
        stack.extend(pin for pin in pins_on[below] if pin[0] != index)
    if len(seen_parts) != len(parts):
        raise ValueError("some parts are not connected to the root except through ground")

    for index, side in reversed(order):  # leaves first
        below = (parts[index].neg, parts[index].pos)[side]
        hanging = [links[i, s] for i, s in pins_on.get(below, []) if i != index]
        if below != GROUND and not hanging:
            raise ValueError(f"{parts[index].name} ends on a node with nothing else on it")
        down = 0.0 if below == GROUND else 1.0 / sum(1.0 / link for link in hanging)
        links[index, 1 - side] = down
        links[index, side] = port_resistance(parts[index], dt) + down
    return links
