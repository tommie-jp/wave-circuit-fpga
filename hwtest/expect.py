"""What the integer model says the board must give for the words of the source: the
outputs, their CRC and the clock count of a sample."""

from __future__ import annotations

import zlib
from dataclasses import dataclass

import numpy as np

from wavesim.fixed_sim import simulate_fixed
from wavesim.verilog import clocks_per_tick

from .design import FMT, Design


@dataclass(frozen=True)
class Expected:
    samples: int  # outputs the CRC covers
    words: tuple[int, ...]  # the first ``depth`` outputs, in LSB
    crc: int
    busy: int  # clocks from the start of a sample to its end
    step: int
    mod: int


def expected_of(design: Design, samples: int) -> Expected:
    """Run the integer model on the words of the source. It is slow: about 20 s for a
    second of sound of the bridge at 32 ticks."""
    count = max(samples, design.depth)
    words = design.source.words(count)
    one_volt = 1 << FMT.frac_bits
    result = simulate_fixed(
        design.net,
        lambda n: words[n] / one_volt,
        count,
        ticks=design.ticks,
        observe_node=design.node,
        fmt=FMT,
        sample_rate_hz=design.sample_rate_hz,
    )
    if not result.fits_registers(FMT):
        raise ValueError(f"{design.name} does not fit the registers: the Verilog would differ")
    outputs = np.round(result.output * one_volt).astype("<i4")
    return Expected(
        samples=samples,
        words=tuple(int(x) for x in outputs[: design.depth]),
        crc=zlib.crc32(outputs[:samples].tobytes()),
        # the ticks, one clock to store the states, one for `done`
        busy=design.ticks * clocks_per_tick(design.net) + 2,
        step=design.step,
        mod=design.mod,
    )
