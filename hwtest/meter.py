"""Reads the meter of rtl/wave_meter.v over a link and judges what it says.

The link is anything with ``transact([(address, value or None), ...]) -> [value, ...]``:
``hw_jtag.Link`` of tommie-circuit-workbook (OpenOCD on the board, vvp in a simulation),
or a fake in the tests.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import IntEnum, IntFlag

from .design import CLOCK_HZ, SAMPLE_RATE_HZ, Design
from .expect import Expected

CTRL_RESTART = 1
CTRL_SNAPSHOT = 2
RATE_TOLERANCE = 0.02  # a PC clock (more so in WSL2) is a rough ruler
_BATCH = 128  # exchanges sent at once: a batch must end within the link's time limit


class Register(IntEnum):
    BUILD = 0
    ID_HIGH = 1
    ID_LOW = 2
    CTRL = 3
    STATUS = 4
    SAMPLES = 5
    CLOCKS = 6
    BUSY_MAX = 7
    LATE = 8
    CRC_END = 9
    CRC = 10
    MEM_START = 11
    OUT = 12
    MEM = 16


class Status(IntFlag):
    RUNNING = 1
    LATE = 2
    MEM_FULL = 4
    CRC_DONE = 8
    SNAPSHOT_PENDING = 16
    ALIVE = 32  # samples are ending: LED0 of the board blinks


class CannotMeasure(Exception):
    """Not a verdict on the circuit: another build is running, or the board does not answer."""


@dataclass(frozen=True)
class Snapshot:
    samples: int
    clocks: int
    busy_max: int
    late: int
    time: float  # of the PC, when it was asked for


@dataclass(frozen=True)
class Reading:
    finished: bool  # the CRC covered all its samples and the memory filled
    snapshot: Snapshot
    crc: int
    words: tuple[int, ...]
    rate_hz: float | None  # samples a second by the PC clock
    alive: bool  # still making samples after the run (LED0 blinks)


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    got: object
    want: object


def default_timeout(samples: int) -> float:
    """Seconds to wait on the board: a broken one that loses every other sample takes
    twice the time of the samples."""
    return 30 + 2 * samples / SAMPLE_RATE_HZ


def clocks_at(samples: int, step: int, mod: int) -> int:
    """The clock counter when the meter takes a snapshot with ``samples`` samples done:
    that is the strobe number ``samples + 1``, on clock ``ceil((samples + 1) * mod / step) - 1``."""
    return ((samples + 1) * mod + step - 1) // step - 1


def measure(
    link,
    design: Design,
    samples: int,
    build_mark: int,
    *,
    rate_seconds: float | None = None,
    timeout: float | None = None,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> Reading:
    """Check who answers, start the meter over, and read what it measured."""
    timeout = default_timeout(samples) if timeout is None else timeout
    _identify(link, design, build_mark)
    link.transact(
        [
            (Register.CRC_END, samples),
            (Register.MEM_START, 0),
            (Register.CTRL, CTRL_RESTART),
        ]
    )
    rate_hz = None
    if rate_seconds is not None:
        first = _snapshot(link, timeout, clock)
        sleep(rate_seconds)
        second = _snapshot(link, timeout, clock)
        rate_hz = (second.samples - first.samples) / (second.time - first.time)
    done = Status.CRC_DONE | Status.MEM_FULL
    finished = _wait(link, lambda status: status & done == done, timeout, clock)
    snapshot = _snapshot(link, timeout, clock)
    status, crc = link.transact([(Register.STATUS, None), (Register.CRC, None)])
    alive = bool(Status(status) & Status.ALIVE)
    return Reading(finished, snapshot, crc, _memory(link, design.depth), rate_hz, alive)


def _identify(link, design: Design, build_mark: int) -> None:
    build, high, low = link.transact(
        [(Register.BUILD, None), (Register.ID_HIGH, None), (Register.ID_LOW, None)]
    )
    if (build, high << 32 | low) != (build_mark, design.id_value):
        raise CannotMeasure(
            f"another circuit is running: build {build:08x} (wrote {build_mark:08x}), "
            f"id {(high << 32 | low):016x} (wrote {design.id_value:016x})"
        )


def _wait(link, is_ready, timeout: float, clock: Callable[[], float]) -> bool:
    end = clock() + timeout
    polls = 0
    while True:
        (status,) = link.transact([(Register.STATUS, None)])
        if is_ready(Status(status)):
            return True
        polls += 1
        if clock() > end or polls > 100_000:  # the second stop is for a clock that stands still
            return False


def _snapshot(link, timeout: float, clock: Callable[[], float]) -> Snapshot:
    asked = clock()
    link.transact([(Register.CTRL, CTRL_SNAPSHOT)])
    if not _wait(link, lambda status: not status & Status.SNAPSHOT_PENDING, timeout, clock):
        raise CannotMeasure("no sample strobe: the snapshot was never taken")
    samples, clocks, busy_max, late = link.transact(
        [(r, None) for r in (Register.SAMPLES, Register.CLOCKS, Register.BUSY_MAX, Register.LATE)]
    )
    return Snapshot(samples, clocks, busy_max, late, asked)


def _memory(link, depth: int) -> tuple[int, ...]:
    words: list[int] = []
    for first in range(0, depth, _BATCH):
        answers = link.transact(
            [(Register.MEM, i) for i in range(first, min(first + _BATCH, depth))]
        )
        words += [word - (1 << 32) if word >> 31 else word for word in answers]
    return tuple(words)


def judge(reading: Reading, expected: Expected) -> list[Check]:
    """A pass means: the strobe is as designed, every sample ends in time, and the outputs
    at that speed are those of the integer model, bit for bit. It is real time only where
    the strobe is the circuit's sample rate (not for the crystal radio)."""
    s = reading.snapshot
    want_clocks = clocks_at(s.samples, expected.step, expected.mod)
    checks = [
        Check("finished", reading.finished, reading.finished, True),
        Check("alive", reading.alive, reading.alive, True),
        Check("clocks", s.clocks == want_clocks, s.clocks, want_clocks),
        Check("late", s.late == 0, s.late, 0),
        Check("busy clocks", s.busy_max == expected.busy, s.busy_max, expected.busy),
        Check("crc", reading.crc == expected.crc, f"{reading.crc:08x}", f"{expected.crc:08x}"),
        _first_outputs(reading.words, expected.words),
    ]
    if reading.rate_hz is not None:
        strobe_hz = CLOCK_HZ * expected.step / expected.mod
        ok = abs(reading.rate_hz / strobe_hz - 1) <= RATE_TOLERANCE
        want = f"{strobe_hz:.0f} +-{RATE_TOLERANCE:.0%}"
        checks.append(Check("rate", ok, f"{reading.rate_hz:.0f}", want))
    return checks


def _first_outputs(got: tuple[int, ...], want: tuple[int, ...]) -> Check:
    wrong = next((n for n, (a, b) in enumerate(zip(got, want, strict=True)) if a != b), None)
    said = f"{len(want)} equal" if wrong is None else f"sample {wrong}: {got[wrong]}"
    wanted = f"{len(want)} equal" if wrong is None else f"sample {wrong}: {want[wrong]}"
    return Check("first outputs", wrong is None, said, wanted)
