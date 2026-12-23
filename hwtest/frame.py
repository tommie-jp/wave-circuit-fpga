"""The frames between the PC and rtl/wave_serial.v over the board's USB serial.

The PC sends one block and waits for the answer, because the BL616 on the board loses
bytes when it sends and receives at the same time. All numbers are little-endian.

    request  A5 5A, command, options, count (2), count x sample (3)
    reply    5A A5, command, options, words (2), build (4), underruns (2),
             CRC-32 of the samples (4), words x output (4), CRC-32 of the outputs (4)

``options``: bit 0 starts over (the circuit's waves and states, the speaker's queue),
bits 4 to 7 halve the speaker's volume that many times. ``PROCESS`` answers with the
output of every sample; ``PLAY`` sends the outputs to the speaker and answers with none.
``GAIN`` has one sample, the gain x 256: from then on every sample is multiplied by it on
its way into the circuit (:func:`amplified`). It is 1 when the board starts.
"""

from __future__ import annotations

import struct
import zlib
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np

from .meter import CannotMeasure

PROCESS, PLAY, GAIN = 1, 2, 3
MAX_BLOCK = 2048  # samples; the input buffer of rtl/wave_serial.v
PROCESS_BLOCK = 1024  # an answer of 4 KB, which the BL616 passes on whole
SAMPLE_BITS = 24
MAX_VOLUME_SHIFT = 15
GAIN_ONE = 256  # the gain has 8 bits below the point
MAX_GAIN = 65535 / GAIN_ONE  # and 16 bits in all
_REQUEST = struct.Struct("<2sBBH")
_REPLY = struct.Struct("<2sBBHIHI")
_REQUEST_MAGIC, _REPLY_MAGIC = b"\xa5\x5a", b"\x5a\xa5"


class Link(Protocol):
    def transfer(
        self, requests: Sequence[bytes], reply_lengths: Sequence[int]
    ) -> Iterator[bytes]: ...


@dataclass(frozen=True)
class Reply:
    words: np.ndarray  # int32, in LSB
    underruns: int  # times the speaker ran out of samples in the middle of a sound


def request(cmd: int, words: np.ndarray, *, reset: bool = False, volume_shift: int = 0) -> bytes:
    words = np.asarray(words, np.int64)
    if words.size > MAX_BLOCK:
        raise ValueError(f"a block holds at most {MAX_BLOCK} samples")
    limit = 1 << (SAMPLE_BITS - 1)
    if words.size and not (-limit <= words.min() and words.max() < limit):
        raise ValueError(f"a sample does not fit {SAMPLE_BITS} bits")
    if not 0 <= volume_shift <= MAX_VOLUME_SHIFT:
        raise ValueError(f"volume_shift must be 0 to {MAX_VOLUME_SHIFT}")
    header = _REQUEST.pack(_REQUEST_MAGIC, cmd, volume_shift << 4 | reset, words.size)
    return header + words.astype("<i4").view(np.uint8).reshape(-1, 4)[:, :3].tobytes()


def _gain_word(gain: float) -> int:
    if not 0.0 <= gain <= MAX_GAIN:  # also refuses nan
        raise ValueError(f"the gain must be 0 to {MAX_GAIN:.2f}")
    return round(gain * GAIN_ONE)


def gain_request(gain: float) -> bytes:
    return request(GAIN, np.array([_gain_word(gain)]))


def amplified(words: np.ndarray, gain: float) -> np.ndarray:
    """What the board makes of the samples before the circuit, bit for bit."""
    limit = 1 << (SAMPLE_BITS - 1)
    scaled = (np.asarray(words, np.int64) * _gain_word(gain) + GAIN_ONE // 2) // GAIN_ONE
    return np.clip(scaled, -limit, limit - 1)


def reply_length(cmd: int, count: int) -> int:
    return _REPLY.size + (4 * count if cmd == PROCESS else 0) + 4


def parse_reply(data: bytes, sent: bytes, build: int) -> Reply:
    """What the board answered to ``sent``. A reply that is short, damaged or from another
    circuit raises :class:`CannotMeasure`: it says nothing about the circuit."""
    _, cmd, options, count = _REQUEST.unpack_from(sent)
    expected = reply_length(cmd, count)
    if len(data) != expected:
        raise CannotMeasure(f"the reply has {len(data)} bytes, not {expected}")
    magic, got_cmd, got_options, words, got_build, underruns, crc_in = _REPLY.unpack_from(data)
    if magic != _REPLY_MAGIC or got_cmd != cmd or words != (count if cmd == PROCESS else 0):
        raise CannotMeasure("the header of the reply is damaged")
    if got_build != build:
        raise CannotMeasure(f"another circuit is running: build {got_build:08x}, not {build:08x}")
    if got_options != options:  # the board echoes what it heard: the reset and the volume
        raise CannotMeasure("the options were damaged on the way to the board")
    if crc_in != zlib.crc32(sent[_REQUEST.size :]):
        raise CannotMeasure("the samples were damaged on the way to the board")
    body = data[_REPLY.size : -4]
    if struct.unpack("<I", data[-4:])[0] != zlib.crc32(body):
        raise CannotMeasure("the outputs were damaged on the way back")
    return Reply(np.frombuffer(body, "<i4").copy(), underruns)


def process_block(link: Link, sent: bytes, build: int) -> Reply:
    """One request made with :func:`request`, and its reply."""
    return next(iter(_exchange(link, [sent], build)))


def _exchange(link: Link, requests: list[bytes], build: int) -> Iterator[Reply]:
    lengths = [reply_length(sent[2], _REQUEST.unpack_from(sent)[3]) for sent in requests]
    for sent, data in zip(requests, link.transfer(requests, lengths), strict=True):
        yield parse_reply(data, sent, build)


def _blocks(cmd: int, words: np.ndarray, block: int, volume_shift: int) -> list[bytes]:
    """The requests of a whole signal; only the first one starts over."""
    return [
        request(cmd, words[at : at + block], reset=at == 0, volume_shift=volume_shift)
        for at in range(0, len(words), block)
    ]


def process(link: Link, words: np.ndarray, build: int, block: int = PROCESS_BLOCK) -> np.ndarray:
    """Every sample through the circuit on the board, from a circuit that starts over."""
    replies = _exchange(link, _blocks(PROCESS, words, block, 0), build)
    return np.concatenate([reply.words for reply in replies] or [np.empty(0, "<i4")])


def play(
    link: Link, words: np.ndarray, build: int, volume_shift: int, block: int = MAX_BLOCK
) -> int:
    """Every sample through the circuit to the board's speaker. Returns the underruns."""
    underruns = 0
    for reply in _exchange(link, _blocks(PLAY, words, block, volume_shift), build):
        underruns = reply.underruns
    return underruns


def play_with_gain(
    link: Link,
    blocks: Iterable[np.ndarray],
    build: int,
    volume_shift: int,
    new_gain: Callable[[], float | None],
) -> int:
    """Play blocks one by one, asking ``new_gain`` before each whether the gain changes
    (None: it stays). Returns the underruns.

    The gain goes out between two blocks, when the board is not sending: nothing is on the
    line in both directions at once."""
    underruns = 0
    for number, words in enumerate(blocks):
        gain = new_gain()
        if gain is not None:
            process_block(link, gain_request(gain), build)
        sent = request(PLAY, words, reset=number == 0, volume_shift=volume_shift)
        underruns = process_block(link, sent, build).underruns
    return underruns
