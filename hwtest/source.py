"""What the meter feeds the circuit: the same integers in Python and on the board.

``words(n)`` is what the first ``n`` samples get. ``instance(w)`` is the Verilog that
makes them in the top module (it drives ``source_next`` and takes ``advance``), from the
module ``rtl`` and the generated modules ``tables()``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import ClassVar, Protocol

import numpy as np

_MASK = 0xFFFFFFFF
_PHASE_BITS = 32
_SINE_ADDRESS_BITS = 10  # 1024 steps a turn
_SINE_BITS = 18  # signed
_ENVELOPE_ONE = 1 << 16
# (2^17 peak of the sine) x (2^16 = envelope 1) >> 13 = 2^20 = 1 V
_AM_SHIFT = 13


class Source(Protocol):
    rtl: ClassVar[str]  # the file of rtl/

    def words(self, count: int) -> np.ndarray: ...
    def instance(self, width: int) -> str: ...
    def tables(self) -> str: ...


@dataclass(frozen=True)
class Noise:
    """xorshift32, its top ``bits`` bits: within +-2^(bits-1) LSB (rtl/wave_noise.v)."""

    bits: int
    seed: int = 0x2545F491
    rtl: ClassVar[str] = "wave_noise.v"

    def words(self, count: int) -> np.ndarray:
        words = np.empty(count, np.int64)
        state = self.seed
        for n in range(count):
            state ^= (state << 13) & _MASK
            state ^= state >> 17
            state ^= (state << 5) & _MASK
            word = state >> (32 - self.bits)
            words[n] = word - (1 << self.bits) if word >> (self.bits - 1) else word
        return words

    def instance(self, width: int) -> str:
        params = f".W({width}), .BITS({self.bits}), .SEED(32'h{self.seed:08x})"
        return f"""    wave_noise #({params}) u_source (
        .clk(clk), .rst(rst), .advance(advance), .word(source_next)
    );"""

    def tables(self) -> str:
        return ""


def _sine_table() -> np.ndarray:
    turn = 1 << _SINE_ADDRESS_BITS
    peak = (1 << (_SINE_BITS - 1)) - 1
    return np.array([round(peak * math.sin(2.0 * math.pi * i / turn)) for i in range(turn)])


@dataclass(frozen=True)
class Am:
    """A 1 V carrier (1 V = 2^20), 50 % modulated by a sine tone (rtl/wave_am.v), at
    ``sample_rate_hz`` samples of the circuit a second."""

    carrier_hz: float
    tone_hz: float
    sample_rate_hz: float
    rtl: ClassVar[str] = "wave_am.v"

    @property
    def steps(self) -> tuple[int, int]:
        """Phase a sample of the carrier and of the tone, 2^32 = one turn."""
        turn = 1 << _PHASE_BITS
        return tuple(round(f / self.sample_rate_hz * turn) for f in (self.carrier_hz, self.tone_hz))  # type: ignore[return-value]

    def words(self, count: int) -> np.ndarray:
        table = _sine_table()
        n = np.arange(count, dtype=np.int64)
        shift = _PHASE_BITS - _SINE_ADDRESS_BITS
        carrier, tone = (table[((n * step) & _MASK) >> shift] for step in self.steps)
        envelope = _ENVELOPE_ONE + (tone >> 2)
        return (envelope * carrier) >> _AM_SHIFT

    def instance(self, width: int) -> str:
        carrier, tone = self.steps
        params = f".W({width}), .CARRIER_STEP(32'd{carrier}), .TONE_STEP(32'd{tone})"
        return f"""    wave_am #({params}) u_source (
        .clk(clk), .rst(rst), .advance(advance), .word(source_next)
    );"""

    def tables(self) -> str:
        mask = (1 << _SINE_BITS) - 1
        values = _sine_table()
        lines = [
            "// a turn of a sine, peak 2^17 - 1",
            "module wave_sine_table (",
            "    input  wire               clk,",
            f"    input  wire [{_SINE_ADDRESS_BITS - 1}:0]         address,",
            f"    output reg  signed [{_SINE_BITS - 1}:0] value",
            ");",
            f"    reg signed [{_SINE_BITS - 1}:0] mem [0:{len(values) - 1}];",
            "    initial begin",
            *(
                f"        mem[{i}] = {_SINE_BITS}'h{int(v) & mask:05x};"
                for i, v in enumerate(values)
            ),
            "    end",
            "    always @(posedge clk) value <= mem[address];",
            "endmodule",
            "",
        ]
        return "\n".join(lines)
