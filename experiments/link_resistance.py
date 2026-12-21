"""Ticks needed with the fixed rule (link = port / 2) and with adapted links.

Run from the project root:  .venv/bin/python -m experiments.link_resistance
"""

from __future__ import annotations

from wavesim.convergence import ticks_needed
from wavesim.links import adapted_links
from wavesim.netlist import LC_LOWPASS_5, Netlist, Part, node_count, rc_ladder, resistor_chain


def divider(upper: float, lower: float) -> Netlist:
    return (Part("Vs", "V", 1, 0, 50.0), Part("Ra", "R", 1, 2, upper), Part("Rb", "R", 2, 0, lower))


CIRCUITS: tuple[tuple[str, Netlist], ...] = (
    ("resistor chain x4", resistor_chain(4)),
    ("resistor chain x16", resistor_chain(16)),
    ("resistor chain x64", resistor_chain(64)),
    ("divider 10 / 1e7", divider(10.0, 1e7)),
    ("divider 1e3 / 1e7", divider(1e3, 1e7)),
    ("RC ladder x1", rc_ladder(1)),
    ("RC ladder x8", rc_ladder(8)),
    ("RC ladder x64", rc_ladder(64)),
    ("LC low-pass", LC_LOWPASS_5),
)


def main() -> None:
    print("ticks for 24 bit; adapted links with the root at the source or at the far end")
    for label, net in CIRCUITS:
        fixed = ticks_needed(net, include_states=False).for_24_bits
        at_source = ticks_needed(
            net, include_states=False, link_ohm=adapted_links(net, 1)
        ).for_24_bits
        far_node = node_count(net)
        at_far_end = ticks_needed(
            net, include_states=False, link_ohm=adapted_links(net, far_node)
        ).for_24_bits
        print(
            f"{label:19s} parts {len(net):3d}   port / 2: {fixed:6d}"
            f"   adapted, root at source: {at_source:4d}   root at node {far_node}: {at_far_end:4d}"
        )


if __name__ == "__main__":
    main()
