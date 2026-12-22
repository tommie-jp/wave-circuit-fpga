"""What the integer model says the board must give: the source words the meter makes,
the outputs, their CRC and the clock count of a sample."""

from __future__ import annotations

import zlib
from dataclasses import dataclass

import numpy as np

from wavesim.fixed_sim import simulate_fixed

from .design import FMT, Design

# the generator of rtl/wave_meter.v: xorshift32, its top SOURCE_BITS bits are the word
SEED = 0x2545F491
SOURCE_BITS = 20  # +-0.5 V with 1 V = 2^20
_MASK = 0xFFFFFFFF


def source_words(count: int) -> np.ndarray:
    """The first ``count`` words the meter gives the circuit after it starts over."""
    words = np.empty(count, np.int64)
    state = SEED
    for n in range(count):
        state ^= (state << 13) & _MASK
        state ^= state >> 17
        state ^= (state << 5) & _MASK
        word = state >> (32 - SOURCE_BITS)
        words[n] = word - (1 << SOURCE_BITS) if word >> (SOURCE_BITS - 1) else word
    return words


@dataclass(frozen=True)
class Expected:
    samples: int  # outputs the CRC covers
    words: tuple[int, ...]  # the first ``depth`` outputs, in LSB
    crc: int
    busy: int  # clocks from the start of a sample to its end
    step: int
    mod: int


def expected_of(design: Design, samples: int) -> Expected:
    """Run the integer model on the meter's source. It is slow: about 20 s for a second
    of sound of the bridge at 32 ticks."""
    count = max(samples, design.depth)
    words = source_words(count)
    one_volt = 1 << FMT.frac_bits
    result = simulate_fixed(
        design.net,
        lambda n: words[n] / one_volt,
        count,
        ticks=design.ticks,
        observe_node=design.node,
        fmt=FMT,
    )
    if not result.fits_registers(FMT):
        raise ValueError(f"{design.name} does not fit the registers: the Verilog would differ")
    outputs = np.round(result.output * one_volt).astype("<i4")
    return Expected(
        samples=samples,
        words=tuple(int(x) for x in outputs[: design.depth]),
        crc=zlib.crc32(outputs[:samples].tobytes()),
        busy=design.ticks + 2,  # the ticks, one clock to store the states, one for `done`
        step=design.step,
        mod=design.mod,
    )
