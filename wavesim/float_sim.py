"""Floating-point model of the adopted structure.

Two kinds of small calculators, wired exactly as the netlist says:

* a part sees only the waves arriving on its own pins (two, or three for a transistor),
* a net sees only the waves arriving from the pins connected to it.

One tick = every part computes once, then every net computes once. After
``ticks`` ticks the capacitors and inductors advance their state; that is one
sample period. No matrix describing the whole circuit exists anywhere.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from .diode import DiodeModel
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

DEFAULT_LINK_SCALE = 0.5  # link resistance of a pin = port resistance * this
DEFAULT_DIODE_LINK_OHM = 500.0  # a diode has no port resistance; fixed guess
DEFAULT_TRANSISTOR_LINK_OHM = 500.0  # nor has a transistor; same guess on all three pins

# Sample index -> volts. One number drives every voltage source; a sequence gives
# one value per voltage source, in netlist order.
InputSignal = Callable[[int], float | Sequence[float]]


def source_voltages(kinds: np.ndarray, input_voltage: float | Sequence[float]) -> np.ndarray:
    """The input voltage of every part (0 for parts that are not voltage sources)."""
    is_source = kinds == "V"
    values = np.atleast_1d(np.asarray(input_voltage, dtype=float))
    if values.size not in (1, int(is_source.sum())):
        raise ValueError(
            f"input gives {values.size} voltages for {int(is_source.sum())} voltage sources"
        )
    voltages = np.zeros(len(kinds))
    voltages[is_source] = values
    return voltages


@dataclass(frozen=True)
class PartRule:
    """How one kind of part treats the waves arriving at its own pins.

    Each part uses only its own pins' waves (this tick, the last tick, and the end
    of the last two samples), so the rule stays local to the part.

    * ``relax``: take only this share of each tick's change (1 = take it all).
    * ``momentum``: add this share of its own pins' change in the last tick.
      Starts from zero at every sample.
    * ``predict``: at the start of a sample, move this share of the change between
      the last two samples further, instead of starting where the last sample ended.
    """

    relax: float = 1.0
    momentum: float = 0.0
    predict: float = 0.0

    def __post_init__(self) -> None:
        if not (0.0 < self.relax < 2.0 and 0.0 <= self.momentum < 1.0 and self.predict >= 0.0):
            raise ValueError(f"part rule out of range: {self}")


# The same constants for a kind in every circuit (docs/11). Kinds not listed, and
# every kind when no rules are given, keep the plain update (relax 1, no momentum,
# start from where the last sample ended). "Q" is the transistor.
TUNED_PART_RULES: dict[str, PartRule] = {
    "V": PartRule(predict=0.5),
    "C": PartRule(predict=0.5),
    "D": PartRule(relax=0.85, momentum=0.2, predict=0.5),
    "Q": PartRule(momentum=0.2, predict=0.5),
}


@dataclass(frozen=True)
class Waves:
    """Waves travelling from the nets to the pins."""

    parts: np.ndarray  # (two-pin parts, 2): pos pin, neg pin
    transistors: np.ndarray  # (transistors, 3): base, collector, emitter


@dataclass(frozen=True)
class TickResult:
    waves: Waves
    node_voltages: np.ndarray  # index 0 is ground
    currents: np.ndarray  # current through each two-pin part, pos pin to neg pin
    voltages: np.ndarray  # voltage across each two-pin part
    junctions: np.ndarray  # (transistors, 2): vbe, vbc; the next tick starts from here


class WaveNetwork:
    """The parts and nets of one netlist, ready to tick."""

    def __init__(
        self,
        net: Netlist,
        sample_rate_hz: float = DEFAULT_SAMPLE_RATE_HZ,
        link_scale: float = DEFAULT_LINK_SCALE,
        diode_link_ohm: float = DEFAULT_DIODE_LINK_OHM,
        diode: DiodeModel | None = None,
        transistor_link_ohm: float = DEFAULT_TRANSISTOR_LINK_OHM,
        link_ohm: np.ndarray | None = None,
        match_transistor_links: bool = False,
        grounded_emitter_ohm: float | None = None,
    ) -> None:
        """``link_ohm`` gives every pin of every two-pin part its own link resistance
        (shape: parts x 2; a pin on ground may have 0, which removes its link);
        ``link_scale`` and ``diode_link_ohm`` are then not used.
        ``match_transistor_links`` gives every transistor pin the parallel of the port
        resistances of the two-pin parts on its net, instead of ``transistor_link_ohm``.
        With it, ``grounded_emitter_ohm`` gives an emitter on ground the link
        ``base link / forward beta + grounded_emitter_ohm`` instead of the smallest link
        of the transistor: about what the emitter looks like from outside. 100 Ohm cuts
        the common emitter of docs/13 from 440 ticks to 25.
        """
        validate(net)
        if grounded_emitter_ohm is not None and not (
            match_transistor_links and grounded_emitter_ohm > 0.0
        ):
            raise ValueError(
                "grounded_emitter_ohm needs match_transistor_links and a positive value"
            )
        links = (link_scale, diode_link_ohm, transistor_link_ohm)
        if sample_rate_hz <= 0.0 or min(links) <= 0.0:
            raise ValueError("sample rate and link resistances must be positive")
        self.net = net
        self.parts = two_pin_parts(net)
        self.transistors = transistors(net)
        self.diode = diode if diode is not None else DiodeModel()
        dt = 1.0 / sample_rate_hz
        self.kinds = np.array([part.kind for part in self.parts])
        self.port_r = np.array([port_resistance(part, dt) for part in self.parts])
        self.nodes = np.array([[part.pos, part.neg] for part in self.parts])
        self.is_ground = self.nodes == GROUND
        self.diode_indices = tuple(int(k) for k in np.flatnonzero(self.kinds == "D"))
        link_r = np.where(self.kinds == "D", diode_link_ohm, self.port_r * link_scale)
        self.link_r = (
            np.stack([link_r, link_r], axis=1) if link_ohm is None else self._own_links(link_ohm)
        )
        self.q_nodes = np.array([q.pins for q in self.transistors], dtype=int).reshape(-1, 3)
        self.q_is_ground = self.q_nodes == GROUND
        self.q_link_r = (
            self._matched_transistor_links(transistor_link_ohm, grounded_emitter_ohm)
            if match_transistor_links
            else np.full(self.q_nodes.shape, transistor_link_ohm)
        )
        # a pin on ground takes no part in any net, so its conductance is left out
        pin_g = _conductance(self.link_r, ~self.is_ground)
        q_pin_g = _conductance(self.q_link_r, ~self.q_is_ground)
        totals = np.ones(node_count(net) + 1)
        totals[1:] = 0.0
        np.add.at(totals, self.nodes, pin_g)
        np.add.at(totals, self.q_nodes, q_pin_g)
        self.net_weights = pin_g / totals[self.nodes]
        self.q_weights = q_pin_g / totals[self.q_nodes]

    def _own_links(self, link_ohm: np.ndarray) -> np.ndarray:
        links = np.asarray(link_ohm, dtype=float)
        if links.shape != self.nodes.shape:
            raise ValueError(f"link_ohm must have shape {self.nodes.shape}, got {links.shape}")
        positive = np.isfinite(links) & ((links > 0.0) | (self.is_ground & (links == 0.0)))
        if not positive.all():
            raise ValueError("link_ohm must be positive (0 is allowed only on a ground pin)")
        return links.copy()

    def _matched_transistor_links(
        self, fallback_ohm: float, grounded_emitter_ohm: float | None = None
    ) -> np.ndarray:
        """Per pin: the parallel of the port resistances of the two-pin parts on its net.

        A net with no such part gets ``fallback_ohm``; a pin on ground gets the
        smallest link of the same transistor, or, an emitter with ``grounded_emitter_ohm``
        given, ``base link / forward beta + grounded_emitter_ohm``.
        """
        port_r = np.repeat(self.port_r[:, None], 2, axis=1)
        conductance = np.zeros(node_count(self.net) + 1)
        np.add.at(conductance, self.nodes, _conductance(port_r, (port_r > 0.0) & ~self.is_ground))
        on_net = conductance[self.q_nodes]
        links = np.where(on_net > 0.0, 1.0 / np.where(on_net > 0.0, on_net, 1.0), fallback_ohm)
        floating = np.where(self.q_is_ground, np.inf, links)
        matched = np.where(self.q_is_ground, floating.min(axis=1, keepdims=True), links)
        if grounded_emitter_ohm is None:
            return matched
        base, emitter = 0, 2  # the order of Transistor.pins
        for k, transistor in enumerate(self.transistors):
            if self.q_is_ground[k, emitter] and not self.q_is_ground[k, base]:
                beta = transistor.model.forward_beta
                matched[k, emitter] = matched[k, base] / beta + grounded_emitter_ohm
        return matched

    @property
    def part_count(self) -> int:
        """Number of two-pin parts (transistors are counted apart)."""
        return len(self.parts)

    def zero_waves(self) -> Waves:
        return Waves(np.zeros((self.part_count, 2)), np.zeros(self.q_nodes.shape))

    def zero_junctions(self) -> np.ndarray:
        return np.zeros((len(self.transistors), 2))

    def sources(self, input_voltage: float | Sequence[float], state: np.ndarray) -> np.ndarray:
        """Thevenin source of every part for the current sample."""
        return np.select(
            [self.kinds == "V", self.kinds == "C", self.kinds == "L"],
            [source_voltages(self.kinds, input_voltage), state, -state],
            default=0.0,
        )

    def tick(
        self, waves: Waves, sources: np.ndarray, junctions: np.ndarray | None = None
    ) -> TickResult:
        """``junctions`` is where each transistor starts its own Newton iteration."""
        a_pos, a_neg = waves.parts[:, 0], waves.parts[:, 1]
        z_pos, z_neg = self.link_r[:, 0], self.link_r[:, 1]
        seen_voltage = 2.0 * a_pos - 2.0 * a_neg
        seen_resistance = z_pos + z_neg
        currents = (seen_voltage - sources) / (self.port_r + seen_resistance)
        for k in self.diode_indices:  # a diode solves only itself
            currents[k] = self.diode.current_on_line(seen_voltage[k], seen_resistance[k])
        v_pos = 2.0 * a_pos - z_pos * currents
        v_neg = 2.0 * a_neg + z_neg * currents
        to_nets = np.stack([v_pos - a_pos, v_neg - a_neg], axis=1)
        start = junctions if junctions is not None else self.zero_junctions()
        q_to_nets, next_junctions = self._transistors_tick(waves.transistors, start)

        node_voltages = np.zeros(node_count(self.net) + 1)
        np.add.at(node_voltages, self.nodes, self.net_weights * 2.0 * to_nets)
        np.add.at(node_voltages, self.q_nodes, self.q_weights * 2.0 * q_to_nets)
        next_waves = Waves(
            np.where(self.is_ground, -to_nets, node_voltages[self.nodes] - to_nets),
            np.where(self.q_is_ground, -q_to_nets, node_voltages[self.q_nodes] - q_to_nets),
        )
        return TickResult(next_waves, node_voltages, currents, v_pos - v_neg, next_junctions)

    def _transistors_tick(
        self, waves: np.ndarray, junctions: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        """Each transistor solves only itself, from the waves on its three pins."""
        to_nets = np.zeros(waves.shape)
        next_junctions = np.zeros(junctions.shape)
        for k, transistor in enumerate(self.transistors):
            a, z = waves[k], self.q_link_r[k]
            seen = (2.0 * a[0], 2.0 * a[1], 2.0 * a[2])
            vbe, vbc, cur = transistor.model.solve_on_lines(
                seen, (z[0], z[1], z[2]), (junctions[k, 0], junctions[k, 1])
            )
            into_pins = np.array([cur.base, cur.collector, -cur.base - cur.collector])
            to_nets[k] = 2.0 * a - z * into_pins - a
            next_junctions[k] = (vbe, vbc)
        return to_nets, next_junctions

    def rule_arrays(self, rules: Mapping[str, PartRule]) -> tuple[Waves, Waves, Waves]:
        """``relax``, ``momentum`` and ``predict`` for every pin, shaped like :class:`Waves`."""
        unknown = set(rules) - {"V", "R", "C", "L", "D", "Q"}
        if unknown:
            raise ValueError(f"no such kind of part: {sorted(unknown)}")
        plain = PartRule()

        def per_pin(name: str) -> Waves:
            parts = np.array([getattr(rules.get(k, plain), name) for k in self.kinds], dtype=float)
            q_value = float(getattr(rules.get("Q", plain), name))
            return Waves(
                np.repeat(parts.reshape(-1, 1), 2, axis=1), np.full(self.q_nodes.shape, q_value)
            )

        return per_pin("relax"), per_pin("momentum"), per_pin("predict")

    def next_state(self, result: TickResult) -> np.ndarray:
        """Capacitors and inductors remember the wave they just received."""
        reactive = (self.kinds == "C") | (self.kinds == "L")
        return np.where(reactive, result.voltages + self.port_r * result.currents, 0.0)


def _conductance(resistance: np.ndarray, where: np.ndarray) -> np.ndarray:
    """1 / resistance where ``where`` holds, 0 elsewhere."""
    return np.divide(1.0, resistance, out=np.zeros(resistance.shape), where=where)


def simulate(
    net: Netlist,
    input_signal: InputSignal,
    sample_count: int,
    ticks: int,
    observe_node: int,
    part_rules: Mapping[str, PartRule] | None = None,
    **network_options: float | DiodeModel | np.ndarray | None,
) -> np.ndarray:
    """Voltage of ``observe_node`` at every sample. Waves are kept across samples (warm start).

    ``part_rules`` (for example :data:`TUNED_PART_RULES`) changes how each kind of part
    updates the waves on its own pins; ``None`` keeps the plain update.
    """
    if sample_count <= 0 or ticks <= 0:
        raise ValueError("sample_count and ticks must be positive")
    network = WaveNetwork(net, **network_options)  # type: ignore[arg-type]
    if not 1 <= observe_node <= node_count(net):
        raise ValueError(f"observe_node {observe_node} is not a node of the netlist")
    if part_rules is not None:
        return _simulate_with_rules(
            network, input_signal, sample_count, ticks, observe_node, part_rules
        )
    waves = network.zero_waves()
    junctions = network.zero_junctions()
    state = np.zeros(network.part_count)
    output = np.zeros(sample_count)
    for n in range(sample_count):
        sources = network.sources(input_signal(n), state)
        for _ in range(ticks):
            result = network.tick(waves, sources, junctions)
            waves, junctions = result.waves, result.junctions
        state = network.next_state(result)
        output[n] = result.node_voltages[observe_node]
    return output


def _simulate_with_rules(
    network: WaveNetwork,
    input_signal: InputSignal,
    sample_count: int,
    ticks: int,
    observe_node: int,
    part_rules: Mapping[str, PartRule],
) -> np.ndarray:
    relax, momentum, predict = network.rule_arrays(part_rules)
    waves = network.zero_waves()
    junctions = network.zero_junctions()
    state = np.zeros(network.part_count)
    output = np.zeros(sample_count)
    ends: list[Waves] = []  # the waves at the end of the last two samples
    for n in range(sample_count):
        sources = network.sources(input_signal(n), state)
        if len(ends) == 2:
            last, before = ends
            waves = Waves(
                last.parts + predict.parts * (last.parts - before.parts),
                last.transistors + predict.transistors * (last.transistors - before.transistors),
            )
        previous: Waves | None = None
        for _ in range(ticks):
            result = network.tick(waves, sources, junctions)
            parts = waves.parts + relax.parts * (result.waves.parts - waves.parts)
            q = waves.transistors + relax.transistors * (
                result.waves.transistors - waves.transistors
            )
            if previous is not None:
                parts = parts + momentum.parts * (waves.parts - previous.parts)
                q = q + momentum.transistors * (waves.transistors - previous.transistors)
            previous, waves, junctions = waves, Waves(parts, q), result.junctions
        ends = [waves, *ends][:2]
        state = network.next_state(result)
        output[n] = result.node_voltages[observe_node]
    return output
