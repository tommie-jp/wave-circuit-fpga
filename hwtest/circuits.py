"""The circuits that hwtest/audio.py puts between a sound and the speaker.

A sound is a list of words whose full scale is 0.25 V (hwtest/sounds.py). A circuit may
want it larger (a diode barely conducts below 0.5 V) or as the envelope of a carrier (the
detector), and may give out more or less than it got: ``input_words`` and ``level``.

The speaker is turned down by round(log2(level)) halvings, or up below 1. A level far
below what a sound can bring out plays that sound louder than asked, so it is the
largest output, and ``demo_level`` covers a demo sound that brings out much less.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from wavesim.fixed_sim import FixedFormat
from wavesim.netlist import (
    AM_DETECTOR,
    CLIPPER,
    LC_HIGHPASS_1K,
    LC_LOWPASS_1K,
    LC_LOWPASS_5,
    RESONATOR,
    TWIN_T,
    Netlist,
)
from wavesim.verilog import verilog_of

from . import bode, sounds

TICKS = 32


@dataclass(frozen=True)
class Circuit:
    net: Netlist
    node: int  # the output
    title: str  # said when it is played
    demo: str  # the test sound that shows what it does
    reference: float | None = None  # 0 dB of its Bode plot; None: not linear, no plot
    drive: float = 1.0  # a full-scale sound is drive x 0.25 V at the input
    level: float = 1.0  # what comes out for it, in full scales: sets the speaker's volume
    demo_level: float | None = None  # the same for the demo sound alone, when it differs
    carrier_hz: float = 0.0  # above 0: the sound is the envelope of this carrier
    link_shift: int = 0  # FixedFormat.capacitor_link_shift
    max_gain: float = 0.0  # how far `audio knob` may turn the input up; 0: it has no knob

    @property
    def fmt(self) -> FixedFormat:
        return FixedFormat(capacitor_link_shift=self.link_shift)

    def level_for(self, sound: str) -> float:
        """The level of a test sound by its name, or of anything else (a file, a voice)."""
        if sound == self.demo and self.demo_level is not None:
            return self.demo_level
        return self.level

    def input_words(self, words: np.ndarray, rate_hz: int) -> np.ndarray:
        """What goes into the circuit for a sound."""
        if self.carrier_hz:
            amplitude = self.drive * sounds.FULL_SCALE
            return sounds.am(words, self.carrier_hz, rate_hz, amplitude)
        return np.round(np.asarray(words) * self.drive).astype(np.int64)


# between equal source and load resistances half the voltage arrives: 0 dB is reference 2
CIRCUITS = {
    "lc-low-pass-1k": Circuit(
        LC_LOWPASS_1K, 3, "low-pass at 1 kHz", "square", reference=2.0, level=0.5
    ),
    "lc-low-pass": Circuit(
        LC_LOWPASS_5, 3, "low-pass at 5 kHz", "sweep", reference=2.0, level=0.5
    ),
    "lc-high-pass-1k": Circuit(
        LC_HIGHPASS_1K, 3, "high-pass at 1 kHz", "sweep", reference=2.0, level=0.5, link_shift=2
    ),
    "twin-t": Circuit(TWIN_T, 4, "notch at 1.6 kHz", "sweep", reference=1.0),
    "resonator": Circuit(
        # 100 times the input at 1 kHz: a small input keeps the registers from overflowing.
        # A 1 kHz square wave still comes out 7.9 times as large; the clicks only 1/8
        RESONATOR, 2, "rings at 1 kHz", "clicks", reference=1.0, drive=1 / 16,
        level=8.0, demo_level=1 / 8,
    ),
    "clipper": Circuit(
        # at 32 a full-scale sound is 8 V, all the 24 bits of the input hold
        CLIPPER, 2, "two diodes clip at about 0.6 V", "scale", drive=8.0, level=2.6,
        max_gain=32.0,
    ),
    "detector": Circuit(
        AM_DETECTOR, 4, "gets the sound back from a 12 kHz carrier", "scale",
        drive=8.0, level=4.5, carrier_hz=12_000.0, link_shift=2,
    ),
}  # fmt: skip


def verilog(name: str, rate_hz: int) -> str:
    """The Verilog of a circuit for ``rate_hz`` samples a second."""
    circuit = CIRCUITS[name]
    return verilog_of(circuit.net, circuit.node, TICKS, circuit.fmt, rate_hz)


def expected(name: str, inputs: np.ndarray, rate_hz: int) -> np.ndarray:
    """What the board must answer to the input words of a circuit: the integer model."""
    circuit = CIRCUITS[name]
    process = bode.model_processor(circuit.net, circuit.node, TICKS, rate_hz, circuit.fmt)
    return process(inputs)
