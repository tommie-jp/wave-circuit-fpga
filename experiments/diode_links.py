"""Does matching the diode's link resistance to its surroundings keep the waves small?

A diode has no port resistance, so its two links are fixed at 500 Ohm. When the parts
around it are far from 500 Ohm the waves grow beyond the input (docs/13, stage 4).
Here each diode pin instead takes the parallel of the port resistances of the other
two-pin parts on its net, the rule docs/07 uses for transistor pins.

A capacitor with no pin on ground is slow for a reason of its own (docs/13, "fix A":
its links become 3.5 times its port resistance), so the rules are tried with and
without that fix.

Prints, for every circuit with diodes and for every rule: the largest voltage a diode
sees, the largest wave or state in the circuit, and the distance to the reference at
32 ticks. Floating point only.

Run from the project root:  .venv/bin/python -m experiments.diode_links
"""

from __future__ import annotations

import numpy as np

from experiments.diode_table import CIRCUITS
from wavesim.float_sim import DEFAULT_DIODE_LINK_OHM, DEFAULT_LINK_SCALE, InputSignal, WaveNetwork
from wavesim.netlist import GROUND, Netlist, node_count
from wavesim.reference import simulate_mna

TICKS = 32
UNGROUNDED_CAPACITOR_LINK_SCALE = 3.5  # fix A of docs/13

# name: (match the diode links, scale of the matched links, fix A for ungrounded capacitors)
RULES = {
    "500 Ohm": (False, 1.0, False),
    "500 Ohm + A": (False, 1.0, True),
    "matched": (True, 1.0, False),
    "matched + A": (True, 1.0, True),
    "matched x2 + A": (True, 2.0, True),
}


def matched_diode_links(net: Netlist, fallback_ohm: float = DEFAULT_DIODE_LINK_OHM) -> np.ndarray:
    """Link resistance of every pin of every two-pin part (the ``link_ohm`` of WaveNetwork).

    Parts with a port resistance keep the default (port resistance / 2). A diode pin gets
    the parallel of the port resistances of the other parts on its net; ``fallback_ohm``
    when the net has none (two diodes facing each other). A diode pin on ground takes
    the link of the diode's other pin.
    """
    network = WaveNetwork(net)
    has_port = network.port_r > 0.0
    conductance = np.zeros(node_count(net) + 1)
    for port_r, nodes in zip(network.port_r[has_port], network.nodes[has_port], strict=True):
        conductance[nodes[nodes != GROUND]] += 1.0 / port_r
    links = np.repeat((network.port_r * DEFAULT_LINK_SCALE)[:, None], 2, axis=1)
    for k in network.diode_indices:
        on_net = conductance[network.nodes[k]]
        matched = np.where(on_net > 0.0, 1.0 / np.where(on_net > 0.0, on_net, 1.0), fallback_ohm)
        floating = np.where(network.nodes[k] == GROUND, np.inf, matched)
        links[k] = np.where(network.nodes[k] == GROUND, floating.min(), matched)
    return links


def links_for(net: Netlist, rule: str) -> np.ndarray:
    """The ``link_ohm`` of one of RULES."""
    match, scale, fix_a = RULES[rule]
    network = WaveNetwork(net)
    links = matched_diode_links(net) if match else network.link_r.copy()
    for k in network.diode_indices:
        links[k] = links[k] * scale if match else links[k]
    if fix_a:
        ungrounded = (network.kinds == "C") & (network.nodes != GROUND).all(axis=1)
        links[ungrounded] = (network.port_r * UNGROUNDED_CAPACITOR_LINK_SCALE)[ungrounded, None]
    return links


def run(
    network: WaveNetwork, signal: InputSignal, samples: int, node: int, ticks: int
) -> tuple[np.ndarray, float, float]:
    """(output, largest voltage a diode saw, largest wave or state), like float_sim.simulate."""
    waves, state = network.zero_waves(), np.zeros(network.part_count)
    output = np.zeros(samples)
    seen_peak = wave_peak = 0.0
    diodes = list(network.diode_indices)
    for n in range(samples):
        sources = network.sources(signal(n), state)
        for _ in range(ticks):
            seen = 2.0 * waves.parts[diodes, 0] - 2.0 * waves.parts[diodes, 1]
            seen_peak = max(seen_peak, float(np.abs(seen).max()))
            result = network.tick(waves, sources)
            waves = result.waves
            wave_peak = max(wave_peak, float(np.abs(waves.parts).max()))
        state = network.next_state(result)
        wave_peak = max(wave_peak, float(np.abs(state).max()))
        output[n] = result.node_voltages[node]
    return output, seen_peak, wave_peak


def main() -> None:
    header = "".join(f"{rule:>26s}" for rule in RULES)
    print(f"{'circuit':26s}{header}")
    print(f"{'':26s}" + f"{'mV / sees V / wave V':>26s}" * len(RULES))
    worst = dict.fromkeys(RULES, 0.0)
    for name, net, signal, samples, node, _ in CIRCUITS:
        reference = simulate_mna(net, signal, samples, node)
        row = ""
        for rule in RULES:
            network = WaveNetwork(net, link_ohm=links_for(net, rule))
            output, seen_peak, wave_peak = run(network, signal, samples, node, TICKS)
            distance = 1e3 * float(np.abs(output - reference).max())
            worst[rule] = max(worst[rule], distance)
            row += f"{distance:12.4f} /{seen_peak:6.2f} /{wave_peak:5.2f}"
        print(f"{name:26s}{row}")
    print(
        f"{'largest distance (mV)':26s}" + "".join(f"{worst[rule]:12.4f}{'':14s}" for rule in RULES)
    )


if __name__ == "__main__":
    main()
