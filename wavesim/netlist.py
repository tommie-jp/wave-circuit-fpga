"""Netlists: the only description of a circuit that the simulators receive."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Literal

from .bjt import SC1815_GR, BjtModel

Kind = Literal["V", "R", "C", "L", "D"]

GROUND = 0
DEFAULT_SAMPLE_RATE_HZ = 48_000.0


@dataclass(frozen=True)
class Part:
    """One two-pin part.

    kind: V = voltage source with series resistance (value = that resistance),
    R / C / L = resistor / capacitor / inductor (value in ohm / farad / henry),
    D = diode (value unused, anode is ``pos``).
    Nodes are integers; 0 is ground.
    """

    name: str
    kind: Kind
    pos: int
    neg: int
    value: float = 0.0


@dataclass(frozen=True)
class Transistor:
    """One NPN transistor: three pins, solved by itself like a diode."""

    name: str
    collector: int
    base: int
    emitter: int
    model: BjtModel = field(default_factory=BjtModel)

    @property
    def pins(self) -> tuple[int, int, int]:
        """Nodes of the base, collector and emitter, in that order."""
        return (self.base, self.collector, self.emitter)


Element = Part | Transistor
Netlist = tuple[Element, ...]


def pins_of(element: Element) -> tuple[int, ...]:
    if isinstance(element, Transistor):
        return element.pins
    return (element.pos, element.neg)


def two_pin_parts(net: Netlist) -> tuple[Part, ...]:
    return tuple(element for element in net if isinstance(element, Part))


def transistors(net: Netlist) -> tuple[Transistor, ...]:
    return tuple(element for element in net if isinstance(element, Transistor))


def node_count(net: Netlist) -> int:
    """Number of non-ground nodes (nodes are numbered 1..n)."""
    return max(max(pins_of(element)) for element in net)


def port_resistance(part: Part, dt: float) -> float:
    """Resistance of the part's Thevenin model under the trapezoidal rule.

    A diode has no such resistance and returns 0.
    """
    if part.kind in ("V", "R"):
        return part.value
    if part.kind == "C":
        return dt / (2.0 * part.value)
    if part.kind == "L":
        return 2.0 * part.value / dt
    if part.kind == "D":
        return 0.0
    raise ValueError(f"unknown part kind: {part.kind!r}")


def validate(net: Netlist) -> None:
    """Fail fast on netlists the simulators cannot handle."""
    if not net:
        raise ValueError("netlist is empty")
    names = [element.name for element in net]
    if len(set(names)) != len(names):
        raise ValueError("part names must be unique")
    if not two_pin_parts(net):
        raise ValueError("netlist has no two-pin part")
    for element in net:
        pins = pins_of(element)
        if min(pins) < 0:
            raise ValueError(f"{element.name}: node numbers must be >= 0")
        if len(set(pins)) != len(pins):
            raise ValueError(f"{element.name}: two pins are on the same node")
        if isinstance(element, Part) and element.kind != "D" and element.value <= 0.0:
            raise ValueError(f"{element.name}: value must be positive")
    used = {node for element in net for node in pins_of(element)}
    if GROUND not in used:
        raise ValueError("netlist has no ground (node 0)")
    missing = set(range(1, node_count(net) + 1)) - used
    if missing:
        raise ValueError(f"unused node numbers: {sorted(missing)}")


# Figure 01 of the memo: a bridge that cannot be reduced to series / parallel.
BRIDGE: Netlist = (
    Part("Vs", "V", 1, 0, 50.0),
    Part("R1", "R", 1, 2, 1e3),
    Part("R2", "R", 1, 3, 2.2e3),
    Part("C1", "C", 2, 0, 100e-9),
    Part("C2", "C", 3, 0, 47e-9),
    Part("L1", "L", 2, 3, 10e-3),
    Part("R3", "R", 3, 0, 4.7e3),
)

# Figure 03: same shape, values changed so that L1 and C2 ring at about 1.6 kHz.
RINGING_BRIDGE: Netlist = (
    Part("Vs", "V", 1, 0, 50.0),
    Part("R1", "R", 1, 2, 100.0),
    Part("R2", "R", 1, 3, 10e3),
    Part("C1", "C", 2, 0, 100e-9),
    Part("C2", "C", 3, 0, 100e-9),
    Part("L1", "L", 2, 3, 100e-3),
    Part("R3", "R", 3, 0, 100e3),
)

# Figure 05: diode detector (the detector stage of an AM radio).
DETECTOR: Netlist = (
    Part("Vs", "V", 1, 0, 50.0),
    Part("D1", "D", 1, 2),
    Part("C1", "C", 2, 0, 100e-9),
    Part("R1", "R", 2, 0, 10e3),
)


# Figure 09: 5th-order Butterworth low-pass, 5 kHz, terminated in 50 Ohm at both ends.
# Inductors sit between two nets with no pin on ground.
LC_LOWPASS_5: Netlist = (
    Part("Vs", "V", 1, 0, 50.0),
    Part("C1", "C", 1, 0, 393e-9),
    Part("L2", "L", 1, 2, 2.58e-3),
    Part("C3", "C", 2, 0, 1.27e-6),
    Part("L4", "L", 2, 3, 2.58e-3),
    Part("C5", "C", 3, 0, 393e-9),
    Part("RL", "R", 3, 0, 50.0),
)

# The same low-pass at 1 kHz (L and C five times as large): the cutoff is low enough to
# hear on a voice (hwtest/audio.py).
LC_LOWPASS_1K: Netlist = tuple(
    replace(p, value=5 * p.value) if p.kind in ("L", "C") else p for p in LC_LOWPASS_5
)

# The high-pass that goes with LC_LOWPASS_1K: 5th-order Butterworth, 1 kHz, 50 Ohm at both
# ends. Its series capacitors have no pin on ground and need the longer links of
# FixedFormat(capacitor_link_shift=2) to settle in 32 ticks (docs/13).
LC_HIGHPASS_1K: Netlist = (
    Part("Vs", "V", 1, 0, 50.0),
    Part("L1", "L", 1, 0, 12.9e-3),
    Part("C2", "C", 1, 2, 1.97e-6),
    Part("L3", "L", 2, 0, 3.98e-3),
    Part("C4", "C", 2, 3, 1.97e-6),
    Part("L5", "L", 3, 0, 12.9e-3),
    Part("RL", "R", 3, 0, 50.0),
)

# A series L and C ringing at 1 kHz with Q = 100: at 1 kHz the voltage on C grows to 100
# times the source, and a click rings for some 0.1 s.
RESONATOR: Netlist = (
    Part("Vs", "V", 1, 0, 50.0),
    Part("L1", "L", 1, 2, 0.796),
    Part("C1", "C", 2, 0, 31.8e-9),
)

# DETECTOR with values for a sound on a carrier of 12 kHz: D1, C1 and R1 follow the
# envelope, R2 and C2 take off the carrier, C3 takes off the direct voltage.
AM_DETECTOR: Netlist = (
    Part("Vs", "V", 1, 0, 50.0),
    Part("D1", "D", 1, 2),
    Part("C1", "C", 2, 0, 10e-9),
    Part("R1", "R", 2, 0, 10e3),
    Part("R2", "R", 2, 3, 10e3),
    Part("C2", "C", 3, 0, 8.2e-9),
    Part("C3", "C", 3, 4, 100e-9),
    Part("RL", "R", 4, 0, 100e3),
)

# Figure 11: twin-T notch at 1/(2 pi R C) = 1.59 kHz. Two paths meet at the output.
TWIN_T: Netlist = (
    Part("Vs", "V", 1, 0, 50.0),
    Part("R1", "R", 1, 2, 10e3),
    Part("R2", "R", 2, 4, 10e3),
    Part("C3", "C", 2, 0, 20e-9),
    Part("C1", "C", 1, 3, 10e-9),
    Part("C2", "C", 3, 4, 10e-9),
    Part("R3", "R", 3, 0, 5e3),
    Part("RL", "R", 4, 0, 100e3),
)

# Figure 13: two diodes facing opposite ways on one net clip the sine.
CLIPPER: Netlist = (
    Part("Vs", "V", 1, 0, 50.0),
    Part("R1", "R", 1, 2, 1e3),
    Part("D1", "D", 2, 0),
    Part("D2", "D", 0, 2),
    Part("C1", "C", 2, 0, 47e-9),
)

# Figure 15: voltage doubler (Greinacher). D2 has no pin on ground, C1 is in series.
DOUBLER: Netlist = (
    Part("Vs", "V", 1, 0, 50.0),
    Part("C1", "C", 1, 2, 1e-6),
    Part("D1", "D", 0, 2),
    Part("D2", "D", 2, 3),
    Part("C2", "C", 3, 0, 470e-9),
    Part("RL", "R", 3, 0, 47e3),
)


# Figure 20: common-emitter amplifier. Two sources: the signal and the 9 V supply.
CE_AMPLIFIER: Netlist = (
    Part("Vs", "V", 1, 0, 50.0),
    Part("Vcc", "V", 2, 0, 1.0),
    Part("C1", "C", 1, 3, 100e-9),
    Part("R1", "R", 2, 3, 47e3),
    Part("R2", "R", 3, 0, 10e3),
    Part("R3", "R", 2, 4, 4.7e3),
    Transistor("Q1", collector=4, base=3, emitter=5, model=SC1815_GR),
    Part("R4", "R", 5, 6, 100.0),
    Part("R5", "R", 6, 0, 1e3),
    Part("C2", "C", 6, 0, 2.2e-6),
)

# docs/13, stage 6: one transistor, wired the two ways the memo proposes. Two sources:
# the input behind 10 kOhm and the 9 V supply.
# Emitter follower: the output is the emitter (node 3), which follows the base.
EMITTER_FOLLOWER: Netlist = (
    Part("Vin", "V", 1, 0, 10e3),
    Part("Vcc", "V", 2, 0, 1.0),
    Transistor("Q1", collector=2, base=1, emitter=3, model=SC1815_GR),
    Part("Re", "R", 3, 0, 1e3),
)

# Common emitter: the output is the collector (node 3). A 2 V input saturates the transistor.
COMMON_EMITTER: Netlist = (
    Part("Vin", "V", 1, 0, 10e3),
    Part("Vcc", "V", 2, 0, 1.0),
    Part("Rc", "R", 2, 3, 4.7e3),
    Transistor("Q1", collector=3, base=1, emitter=0, model=SC1815_GR),
)

# Figure 22: medium-wave AM superheterodyne tuned to NHK Radio 1 Tokyo (594 kHz).
# Three sources: the antenna, the local oscillator (1049 kHz) and the 9 V supply.
# Q1 mixes (antenna and oscillator both on its base), the IF tank (455 kHz) on its
# collector picks the difference; Q2 amplifies the IF; D1 detects.
# Runs at SUPERHET_SAMPLE_RATE_HZ.
SUPERHET: Netlist = (
    Part("Vant", "V", 1, 0, 50.0),
    Part("Vlo", "V", 2, 0, 50.0),
    Part("Vcc", "V", 3, 0, 1.0),
    Part("L1", "L", 1, 0, 1e-6),
    Part("C1", "C", 1, 0, 71.8e-9),
    Part("C2", "C", 1, 4, 1e-9),
    Part("C3", "C", 2, 4, 1e-9),
    Part("R1", "R", 3, 4, 47e3),
    Part("R2", "R", 4, 0, 10e3),
    Transistor("Q1", collector=5, base=4, emitter=6, model=SC1815_GR),
    Part("R3", "R", 6, 0, 1e3),
    Part("C4", "C", 6, 0, 10e-9),
    Part("L2", "L", 3, 5, 100e-6),
    Part("C5", "C", 3, 5, 1.22e-9),
    Part("R4", "R", 3, 5, 22e3),
    Part("C6", "C", 5, 7, 1e-9),
    Part("R5", "R", 3, 7, 47e3),
    Part("R6", "R", 7, 0, 10e3),
    Transistor("Q2", collector=8, base=7, emitter=9, model=SC1815_GR),
    Part("R7", "R", 9, 0, 100.0),
    Part("L3", "L", 3, 8, 100e-6),
    Part("C7", "C", 3, 8, 1.22e-9),
    Part("R8", "R", 3, 8, 22e3),
    Part("C8", "C", 8, 10, 1e-9),
    Part("D1", "D", 10, 11),
    Part("R9", "R", 10, 0, 100e3),
    Part("C9", "C", 11, 0, 470e-12),
    Part("R10", "R", 11, 0, 100e3),
)
SUPERHET_SAMPLE_RATE_HZ = 20e6

# docs/13, stage 5: the antenna tank (L1, C1) and the detector (D1, C9, R10) of SUPERHET
# and nothing else: what a crystal radio is made of. Runs at SUPERHET_SAMPLE_RATE_HZ and
# needs a strong signal, since nothing amplifies. The output is node 2.
CRYSTAL_RADIO: Netlist = (
    Part("Vant", "V", 1, 0, 50.0),
    Part("L1", "L", 1, 0, 1e-6),
    Part("C1", "C", 1, 0, 71.8e-9),
    Part("D1", "D", 1, 2),
    Part("C9", "C", 2, 0, 470e-12),
    Part("R10", "R", 2, 0, 100e3),
)


# Three circuits with positive feedback (docs/07). Each takes the 9 V supply as a source.

# Emitter-coupled Schmitt trigger: Q1 and Q2 share Re, so switching one helps the other.
# Two sources: the input and the supply. The output is Q2's collector (node 7).
SCHMITT: Netlist = (
    Part("Vin", "V", 1, 0, 50.0),
    Part("Vcc", "V", 2, 0, 1.0),
    Part("Rb", "R", 1, 3, 10e3),
    Part("Rc1", "R", 2, 4, 4.7e3),
    Transistor("Q1", collector=4, base=3, emitter=5, model=SC1815_GR),
    Part("Re", "R", 5, 0, 1e3),
    Part("R1", "R", 4, 6, 22e3),
    Part("R2", "R", 6, 0, 47e3),
    Transistor("Q2", collector=7, base=6, emitter=5, model=SC1815_GR),
    Part("Rc2", "R", 2, 7, 2.2e3),
)

# Astable multivibrator, about 141 Hz. The capacitors differ so that it starts.
# The output is Q1's collector (node 2).
ASTABLE: Netlist = (
    Part("Vcc", "V", 1, 0, 1.0),
    Part("Rc1", "R", 1, 2, 2.2e3),
    Part("Rc2", "R", 1, 4, 2.2e3),
    Part("Rb1", "R", 1, 3, 47e3),
    Part("Rb2", "R", 1, 5, 47e3),
    Part("Ca", "C", 2, 5, 100e-9),
    Part("Cb", "C", 4, 3, 110e-9),
    Transistor("Q1", collector=2, base=3, emitter=0, model=SC1815_GR),
    Transistor("Q2", collector=4, base=5, emitter=0, model=SC1815_GR),
)

# Colpitts oscillator (common collector), about 1.5 kHz. The output is the emitter (node 3).
COLPITTS: Netlist = (
    Part("Vcc", "V", 1, 0, 1.0),
    Part("R1", "R", 1, 2, 47e3),
    Part("R2", "R", 2, 0, 47e3),
    Transistor("Q1", collector=1, base=2, emitter=3, model=SC1815_GR),
    Part("Re", "R", 3, 0, 2.2e3),
    Part("Cc", "C", 2, 4, 1e-6),
    Part("L1", "L", 4, 0, 10e-3),
    Part("C1", "C", 4, 3, 2.2e-6),
    Part("C2", "C", 3, 0, 2.2e-6),
)


def rc_ladder(sections: int) -> Netlist:
    """Source, then ``sections`` times (series 1 kOhm, shunt 100 nF)."""
    parts = [Part("Vs", "V", 1, 0, 50.0)]
    for k in range(sections):
        parts.append(Part(f"R{k}", "R", k + 1, k + 2, 1e3))
        parts.append(Part(f"C{k}", "C", k + 2, 0, 100e-9))
    return tuple(parts)


def resistor_chain(length: int) -> Netlist:
    """Source, ``length`` series 1 kOhm resistors, 1 kOhm load. No shunt path on the way."""
    parts = [Part("Vs", "V", 1, 0, 50.0)]
    parts.extend(Part(f"R{k}", "R", k + 1, k + 2, 1e3) for k in range(length))
    parts.append(Part("RL", "R", length + 1, 0, 1e3))
    return tuple(parts)


# The two circuits above at the size that was also run through LTspice
# (spice/rc-ladder-3.cir, spice/resistor-chain-4.cir). The output is the last node.
RC_LADDER_3: Netlist = rc_ladder(3)
RESISTOR_CHAIN_4: Netlist = resistor_chain(4)
