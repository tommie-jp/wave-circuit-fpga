"""Why does the common emitter of docs/13 need hundreds of ticks, and what mends it?

Every pin of a transistor has a link, and a wave bounces on it for as long as the link
resistance differs from what the transistor looks like from that pin. The collector
and the base are well served by the matched links of docs/07 (the parallel of the
parts on the net). An emitter on ground has no net to match; the rule gives it the
smallest link of the transistor, 4.7 kOhm here, while the emitter looks like about
100 Ohm (base link / beta, plus the emitter's own resistance).

Prints: ticks to settle within 0.1 mV for a steady input, by input voltage and by
the emitter's link; the distance to the reference in a running simulation; and the
frequency of the astable multivibrator, whose two emitters are on ground too.

Run from the project root:  .venv/bin/python -m experiments.common_emitter_ticks  (about 1 min)
"""

from __future__ import annotations

import numpy as np

from wavesim.float_sim import WaveNetwork, simulate
from wavesim.ltspice import load_waveform
from wavesim.measure import oscillation_hz
from wavesim.netlist import ASTABLE, COMMON_EMITTER, DEFAULT_SAMPLE_RATE_HZ
from wavesim.reference import simulate_mna
from wavesim.signals import SUPPLY_V, supply_only, transistor_inputs

OUTPUT_NODE = 3
INPUTS_V = (0.55, 0.62, 0.66, 0.70, 0.74, 0.78, 0.85, 1.2, 2.0)
EMITTER_OHM = (4700.0, 2000.0, 500.0, 300.0, 200.0, 100.0, 60.0, 30.0, 10.0, 1.0)
SETTLED_V = 1e-4
MAX_TICKS = 1200
MATCHED = {"match_transistor_links": True}
RULES = {
    "500 Ohm": {},
    "matched": MATCHED,
    "matched, emitter +100": {**MATCHED, "grounded_emitter_ohm": 100.0},
}


class _FixedLinks(WaveNetwork):
    """A network whose one transistor gets the given links (base, collector, emitter)."""

    links: tuple[float, float, float] = (0.0, 0.0, 0.0)

    def _matched_transistor_links(self, fallback_ohm, grounded_emitter_ohm=None):
        return np.array([self.links], dtype=float)


def ticks_to_settle(network: WaveNetwork, input_v: float) -> int | None:
    """Ticks from a cold start until the collector stays within 0.1 mV; None if it never does."""
    steady = (input_v, SUPPLY_V)
    target = simulate_mna(network.net, lambda n: steady, 3, OUTPUT_NODE)[-1]
    waves, junctions = network.zero_waves(), network.zero_junctions()
    sources = network.sources(steady, np.zeros(network.part_count))
    last_off = 0
    for tick in range(1, MAX_TICKS + 1):
        result = network.tick(waves, sources, junctions)
        waves, junctions = result.waves, result.junctions
        if abs(result.node_voltages[OUTPUT_NODE] - target) > SETTLED_V:
            last_off = tick
    return last_off + 1 if last_off < MAX_TICKS else None


def _row(label: str, network: WaveNetwork) -> None:
    counts = [ticks_to_settle(network, v) for v in INPUTS_V]
    cells = "".join(f"{count if count else f'>{MAX_TICKS}':>7}" for count in counts)
    print(f"{label:26s}{cells}")


def main() -> None:
    print("ticks to settle within 0.1 mV, by steady input (V):")
    print(f"{'':26s}" + "".join(f"{v:7.2f}" for v in INPUTS_V))
    for label, options in RULES.items():
        _row(label, WaveNetwork(COMMON_EMITTER, **options))
    print("the same with base 10 kOhm, collector 4.7 kOhm and the emitter's link set by hand:")
    for ohm in EMITTER_OHM:
        _FixedLinks.links = (10e3, 4.7e3, ohm)
        _row(f"emitter {ohm:g} Ohm", _FixedLinks(COMMON_EMITTER, **MATCHED))

    print("\nrunning simulation (triangle input), largest distance to the reference in mV:")
    reference = simulate_mna(COMMON_EMITTER, transistor_inputs, 241, OUTPUT_NODE)
    for label, options in RULES.items():
        cells = []
        for ticks in (16, 32, 64, 128):
            wave = simulate(COMMON_EMITTER, transistor_inputs, 241, ticks, OUTPUT_NODE, **options)
            cells.append(f"{ticks}: {1e3 * np.abs(wave - reference).max():9.3f}")
        print(f"{label:26s}" + "   ".join(cells))

    time, voltage = load_waveform("astable")
    late = voltage[time > time[-1] / 2.0]
    ltspice_hz = oscillation_hz(late, 1.0 / (time[1] - time[0]))
    print(f"\nastable multivibrator, LTspice {ltspice_hz:.2f} Hz; frequency off by (%):")
    for label, options in list(RULES.items())[1:]:
        cells = []
        for ticks in (32, 64, 128):
            wave = simulate(ASTABLE, supply_only, 2400, ticks, 2, **options)[1200:]
            off = 100.0 * (oscillation_hz(wave, DEFAULT_SAMPLE_RATE_HZ) / ltspice_hz - 1.0)
            cells.append(f"{ticks}: {off:+7.2f}")
        print(f"{label:26s}" + "   ".join(cells))


if __name__ == "__main__":
    main()
