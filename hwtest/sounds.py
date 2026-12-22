"""The sounds that go into the board, as the words of the circuit (1 V = 2^20).

``FULL_SCALE`` is 0.25 V, which every test circuit holds in its registers, and it is the
full scale of the WAV files and of the speaker: a 16-bit sample times 8.
"""

from __future__ import annotations

import math
import subprocess
import wave
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import numpy as np

FULL_SCALE = 1 << 18  # 0.25 V
WORDS_PER_LSB16 = FULL_SCALE >> 15
MEASURE_RATE_HZ = 48_000  # the sample rate of the circuits
SPEAKER_RATE_HZ = 46_875  # 27 MHz / 576, what the board's I2S transmitter gives


def tone(freq_hz: float, count: int, rate_hz: float, amplitude: int = FULL_SCALE) -> np.ndarray:
    n = np.arange(count)
    return np.round(amplitude * np.sin(2.0 * math.pi * freq_hz * n / rate_hz)).astype(np.int64)


def sweep(
    seconds: float,
    rate_hz: float,
    low_hz: float = 20.0,
    high_hz: float = 20_000.0,
    amplitude: int = FULL_SCALE,
) -> np.ndarray:
    """A sine whose frequency rises from ``low_hz`` to ``high_hz`` by the same ratio in
    the same time, so every octave sounds equally long."""
    t = np.arange(round(seconds * rate_hz)) / rate_hz
    ratio = math.log(high_hz / low_hz)
    phase = 2.0 * math.pi * low_hz * seconds / ratio * np.expm1(ratio * t / seconds)
    return np.round(amplitude * np.sin(phase)).astype(np.int64)


def silence(count: int) -> np.ndarray:
    return np.zeros(count, np.int64)


def tone_end(words: np.ndarray, freq_hz: float, rate_hz: int, search_seconds: float = 1.5) -> int:
    """The sample after the first tone of ``freq_hz`` in the first ``search_seconds``, or 0
    when there is none. A tone is at least two windows of 50 ms in a row with most of their
    power within 60 Hz of it, however quiet; a voice spreads its power."""
    size = round(0.05 * rate_hz)
    near = np.abs(np.fft.rfftfreq(size, 1.0 / rate_hz) - freq_hz) <= 60.0
    run = end = 0
    for at in range(0, min(len(words), round(search_seconds * rate_hz)) - size + 1, size):
        power = np.abs(np.fft.rfft(words[at : at + size] * np.hanning(size))) ** 2
        if power[near].sum() > 0.7 * power.sum():
            run += 1
            if run >= 2:
                end = at + size
        elif end:
            break
        else:
            run = 0
    return end


def write_wav(path: Path, words: np.ndarray, rate_hz: int) -> None:
    """16-bit mono; a word beyond full scale is cut off."""
    samples = np.clip(np.round(np.asarray(words) / WORDS_PER_LSB16), -32768, 32767)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate_hz)
        out.writeframes(samples.astype("<i2").tobytes())


def read_wav(path: Path) -> np.ndarray:
    """The words of a WAV file written by :func:`write_wav`."""
    with wave.open(str(path), "rb") as source:
        if source.getnchannels() != 1 or source.getsampwidth() != 2:
            raise ValueError(f"{path}: not 16-bit mono")
        data = source.readframes(source.getnframes())
    return np.frombuffer(data, "<i2").astype(np.int64) * WORDS_PER_LSB16


@contextmanager
def recording(seconds: float, rate_hz: int, path: Path) -> Iterator[None]:
    """Record the default microphone (PulseAudio) into a 16-bit mono WAV file for
    ``seconds`` while the block runs, and wait after it for the end of the file. When the
    block fails, the recorder is stopped at once: the microphone is not left open."""
    path.parent.mkdir(parents=True, exist_ok=True)
    command = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "pulse", "-i", "default"]
    command += ["-t", f"{seconds:g}", "-ac", "1", "-ar", str(rate_hz), "-c:a", "pcm_s16le"]
    process = subprocess.Popen([*command, str(path.resolve())], stderr=subprocess.PIPE)
    try:
        yield
        try:
            _, errors = process.communicate(timeout=seconds + 30)
        except subprocess.TimeoutExpired:
            raise ValueError("the recording did not end: is the microphone available?") from None
        if process.returncode != 0:
            raise ValueError(f"cannot record: {errors.decode(errors='replace')[-500:]}")
    finally:
        if process.poll() is None:
            process.kill()  # the recorder this function started
            process.communicate()


def read_sound(path: Path, rate_hz: int) -> np.ndarray:
    """Any sound file that ffmpeg reads, as mono words at ``rate_hz``."""
    if not Path(path).is_file():
        raise FileNotFoundError(f"no such sound file: {path}")
    command = ["ffmpeg", "-v", "error", "-nostdin", "-i", str(Path(path).resolve())]
    command += ["-ac", "1", "-ar", str(rate_hz), "-f", "s16le", "-"]
    done = subprocess.run(command, capture_output=True, timeout=600)
    if done.returncode != 0:
        raise ValueError(
            f"ffmpeg cannot read {path}: {done.stderr.decode(errors='replace')[-500:]}"
        )
    return np.frombuffer(done.stdout, "<i2").astype(np.int64) * WORDS_PER_LSB16
