"""Print how many ticks different circuits need.

Run from the project root:  .venv/bin/python -m experiments.tick_count
"""

from __future__ import annotations

from wavesim.convergence import ticks_needed
from wavesim.netlist import BRIDGE, RINGING_BRIDGE, Netlist, Part, rc_ladder, resistor_chain


def star(count: int) -> Netlist:
    resistors = tuple(Part(f"R{k}", "R", 1, 0, 1e3 * (1 + k % 10)) for k in range(count))
    return (Part("Vs", "V", 1, 0, 50.0), *resistors)


def divider(upper: float, lower: float) -> Netlist:
    return (Part("Vs", "V", 1, 0, 50.0), Part("Ra", "R", 1, 2, upper), Part("Rb", "R", 2, 0, lower))


def report(label: str, net: Netlist, **options: float) -> None:
    count = ticks_needed(net, include_states=False, **options)  # as docs/04 counts
    print(
        f"{label:28s} parts {len(net):3d}   rate {count.rate_per_tick:6.4f}"
        f"   ticks: 1e-4 {count.for_1e4:6d}   24 bit {count.for_24_bits:6d}"
        f"   1e-12 {count.for_1e12:6d}"
    )


def main() -> None:
    report("bridge (fig. 01)", BRIDGE)
    report("ringing bridge (fig. 03)", RINGING_BRIDGE)
    for sections in (1, 8, 64):
        report(f"RC ladder x{sections}", rc_ladder(sections))
    report("128 resistors on one node", star(128))
    for length in (4, 16, 64):
        report(f"resistor chain x{length}", resistor_chain(length))
    for upper, lower in ((1e3, 1e7), (10.0, 1e7)):
        report(f"divider {upper:g} / {lower:g}", divider(upper, lower))
    for scale in (0.1, 0.25, 0.5, 1.0, 2.0):
        report(f"bridge, link = port x {scale}", BRIDGE, link_scale=scale)


if __name__ == "__main__":
    main()
