"""Check the convergence argument of docs/07 on the linear circuits.

Run from the project root:  .venv/bin/python -m experiments.convergence_theory
"""

from __future__ import annotations

from wavesim.convergence import ticks_needed
from wavesim.float_sim import WaveNetwork
from wavesim.netlist import (
    BRIDGE,
    LC_LOWPASS_5,
    RINGING_BRIDGE,
    TWIN_T,
    Netlist,
    node_count,
    rc_ladder,
    resistor_chain,
)
from wavesim.tick_matrix import tick_spectrum, worst_case_ticks

CIRCUITS: tuple[tuple[str, Netlist], ...] = (
    ("bridge", BRIDGE),
    ("ringing bridge", RINGING_BRIDGE),
    ("LC low-pass", LC_LOWPASS_5),
    ("twin-T", TWIN_T),
    ("RC ladder x8", rc_ladder(8)),
    ("resistor chain x4", resistor_chain(4)),
    ("resistor chain x16", resistor_chain(16)),
)


def main() -> None:
    print("link = port x scale; gain = largest growth of wave power in one tick")
    for label, net in CIRCUITS:
        for scale in (0.1, 0.5, 2.0):
            network = WaveNetwork(net, link_scale=scale)
            spectrum = tick_spectrum(network)
            measured = ticks_needed(net, include_states=False, link_scale=scale)  # as the bound
            print(
                f"{label:19s} scale {scale:3.1f}   gain {spectrum.power_gain:.12f}"
                f"   hidden {spectrum.hidden_modes} (parts - nets"
                f" {network.part_count - node_count(net)})"
                f"   rate {spectrum.visible_rate:.4f} (measured {measured.rate_per_tick:.4f})"
                f"   ticks for 24 bit: worst {worst_case_ticks(network):5d},"
                f" measured {measured.for_24_bits:5d}"
            )


if __name__ == "__main__":
    main()
