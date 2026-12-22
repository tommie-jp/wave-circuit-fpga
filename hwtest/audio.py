"""Sound through the board over its USB serial: test sounds, a comparison with the integer
model, the speaker, and Bode plots.

    python -m hwtest.audio sounds                       # the test sounds as WAV files
    python -m hwtest.audio check                        # the wire: every sound there and back
    python -m hwtest.audio check --circuit lc-low-pass-1k   # the circuit, bit for bit
    python -m hwtest.audio play sweep --circuit lc-low-pass-1k --verify   # to the speaker
    python -m hwtest.audio voice                        # record, then play it plain and filtered
    python -m hwtest.audio bode --circuit lc-low-pass-1k            # in the integer model
    python -m hwtest.audio bode --circuit lc-low-pass-1k --board    # on the board

``--circuit thru`` is a wire in the place of a circuit (rtl/wave_thru.v). ``play`` takes
the name of a test sound or a sound file. Files go to out/audio/. Exit code: 0 pass, 1
fail, 2 could not be measured. The board needs what hwtest/run.py needs, and pyserial.
"""

from __future__ import annotations

import argparse
import math
import subprocess
import sys
import tempfile
import time
import traceback
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from wavesim.fixed_sim import FixedFormat
from wavesim.netlist import LC_LOWPASS_1K, LC_LOWPASS_5, TWIN_T
from wavesim.verilog import verilog_of

from . import bode, frame, serial_board, serial_sim, sounds
from .meter import CannotMeasure

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "out" / "audio"
GRAPH_CLI = REPO / "node_modules" / "graph-fence" / "dist" / "cli.cjs"
TICKS = 32
# name -> (netlist, output node, what 0 dB means: 2 = half the source, between 50 Ohm ends)
CIRCUITS = {
    "lc-low-pass-1k": (LC_LOWPASS_1K, 3, 2.0),
    "lc-low-pass": (LC_LOWPASS_5, 3, 2.0),
    "twin-t": (TWIN_T, 4, 1.0),
}
DB_PER_SHIFT = 20.0 * math.log10(2.0)
DEFAULT_VOLUME_DB = -24.0  # the amplifier can give 3 W: start quiet
THRU = "thru"  # the wire
VOICE_SECONDS = 8.0
VOICE_VOLUME_DB = -18.0  # speech has a much lower average than a sine at the same peak
BEEP_HZ = 1000.0
BEEP_SECONDS = 0.15
LEAD_SECONDS = 0.8  # recorded on top of the seconds asked for: the beep is in it
BEEP_TAIL_SECONDS = 0.05  # the room rings a little longer than the beep
MAX_VOICE_GAIN = 32.0  # 30 dB
QUIET_PEAK = sounds.FULL_SCALE // 200  # -46 dB: nobody spoke
DRAIN_SECONDS = 0.5  # the speaker's queue is empty this long after the last block
SIM_SAMPLES = 2000
EXIT_PASS, EXIT_FAIL, EXIT_CANNOT_MEASURE = 0, 1, 2


def test_sounds(rate_hz: int) -> dict[str, np.ndarray]:
    window = round(bode.WINDOW_SECONDS * rate_hz)
    tones = [sounds.tone(f, window, rate_hz) for f in bode.FREQUENCIES]
    return {
        "sweep": sounds.sweep(3.0, rate_hz),
        "tones": np.concatenate(tones),
        "silence": sounds.silence(rate_hz // 2),
    }


def circuit_verilog(name: str, rate_hz: int) -> str | None:
    """The Verilog of a circuit for ``rate_hz`` samples a second; None for the wire."""
    if name == THRU:
        return None
    net, node, _ = CIRCUITS[name]
    return verilog_of(net, node, TICKS, FixedFormat(), rate_hz)


def expected_outputs(name: str, words: np.ndarray, rate_hz: int) -> np.ndarray:
    """What the board must answer to ``words``: the integer model."""
    if name == THRU:
        return np.asarray(words)
    net, node, _ = CIRCUITS[name]
    return bode.model_processor(net, node, TICKS, rate_hz)(words)


def _write_sounds() -> int:
    for name, words in test_sounds(sounds.MEASURE_RATE_HZ).items():
        path = OUT / "sounds" / f"{name}.wav"
        sounds.write_wav(path, words, sounds.MEASURE_RATE_HZ)
        print(f"{path}  {words.size / sounds.MEASURE_RATE_HZ:.1f} s")
    return EXIT_PASS


@contextmanager
def _link(simulate: bool, circuit: str | None):
    if not simulate:
        with serial_board.open_board(circuit) as opened:
            yield opened
        return
    with tempfile.TemporaryDirectory() as work:
        yield serial_sim.SimLink(Path(work), 1, circuit=circuit), 1


def _compare(link, build: int, name: str, words: np.ndarray, rate_hz: int) -> tuple:
    """(outputs of the board, how many differ from the integer model, seconds taken)."""
    expected = expected_outputs(name, words, rate_hz)
    start = time.monotonic()
    got = frame.process(link, words, build)
    return got, int(np.count_nonzero(got != expected)), time.monotonic() - start


def _check(args) -> int:
    signals = test_sounds(sounds.MEASURE_RATE_HZ)
    # every bit of a word, which no sound at 0.25 V reaches
    signals["random-24-bit"] = np.random.default_rng(1).integers(-(1 << 23), 1 << 23, 48_000)
    if args.sim:  # a simulation is slow: the start of each sound
        signals = {name: words[:SIM_SAMPLES] for name, words in signals.items()}
    if args.circuit != THRU:  # random full-range words overflow a circuit's registers
        del signals["random-24-bit"]
    failed = 0
    rate = sounds.MEASURE_RATE_HZ
    with _link(args.sim, circuit_verilog(args.circuit, rate)) as (link, build):
        print(f"build {build:08x}: {args.circuit}" + (" (simulation)" if args.sim else ""))
        for name, words in signals.items():
            got, wrong, seconds = _compare(link, build, args.circuit, words, rate)
            failed += wrong
            speed = "" if args.sim else f", {words.size / seconds / 1000:.1f} k samples/s"
            print(
                f"  {'ok' if wrong == 0 else 'NG'}  {name}: {words.size} samples, "
                f"{wrong} differ ({seconds:.1f} s{speed})"
            )
            if name == "sweep":
                kind = "-sim" if args.sim else ""
                sounds.write_wav(OUT / f"{args.circuit}-sweep{kind}.wav", got, rate)
    print("PASS" if failed == 0 else "FAIL")
    return EXIT_PASS if failed == 0 else EXIT_FAIL


def volume_shift(volume_db: float) -> int:
    """The halvings of the speaker's volume nearest to ``volume_db``."""
    if not -DB_PER_SHIFT * frame.MAX_VOLUME_SHIFT <= volume_db <= 0.0:
        raise ValueError(f"the volume is -{DB_PER_SHIFT * frame.MAX_VOLUME_SHIFT:.0f} to 0 dB")
    return round(-volume_db / DB_PER_SHIFT)


def speaker_shift(volume_db: float, reference: float) -> int:
    """The shift the board takes: one less for a circuit that halves the voltage
    (``reference`` 2), so that its pass band sounds as loud as the wire."""
    return max(volume_shift(volume_db) - round(math.log2(reference)), 0)


def speaker_words(name: str) -> np.ndarray:
    """A test sound by its name, or a sound file."""
    built_in = test_sounds(sounds.SPEAKER_RATE_HZ)
    if name in built_in:
        return built_in[name]
    words = sounds.read_sound(Path(name), sounds.SPEAKER_RATE_HZ)
    if words.size == 0:
        raise ValueError(f"{name}: no samples in it")
    return words


def heard_db(shift: int, reference: float) -> float:
    """How loud the pass band comes out of the speaker against the wire at full volume:
    the volume moves in steps of 6 dB and cannot go above the wire's."""
    return -DB_PER_SHIFT * (shift + round(math.log2(reference))) + 0.0


def _play(args) -> int:
    reference = 1.0 if args.circuit == THRU else CIRCUITS[args.circuit][2]
    shift = speaker_shift(args.volume_db, reference)
    words = speaker_words(args.sound)
    rate = sounds.SPEAKER_RATE_HZ
    with serial_board.open_board(circuit_verilog(args.circuit, rate)) as (link, build):
        seconds = words.size / rate
        print(
            f"build {build:08x}: {args.sound} through {args.circuit}, {seconds:.1f} s "
            f"at {heard_db(shift, reference):.0f} dB"
        )
        if args.verify:
            got, wrong, _ = _compare(link, build, args.circuit, words, rate)
            sounds.write_wav(OUT / f"{args.circuit}-played.wav", got * int(reference), rate)
            print(
                f"  {'ok' if wrong == 0 else 'NG'}  {words.size} samples, {wrong} differ "
                "from the integer model"
            )
            if wrong:
                return EXIT_FAIL
        start = time.monotonic()
        underruns = frame.play(link, words, build, shift)
        print(f"  sent in {time.monotonic() - start:.1f} s, gaps in the sound: {underruns}")
    return EXIT_PASS if underruns == 0 else EXIT_FAIL


def prepare_voice(words: np.ndarray, rate_hz: int) -> np.ndarray:
    """A recording without the beep and what is before it, its peak at full scale.

    The beep is looked for, not timed: the recorder starts some tenths of a second late.
    A recording whose microphone did not hear the beep is kept from its start."""
    end = sounds.tone_end(words, BEEP_HZ, rate_hz)
    voice = words[end + round(BEEP_TAIL_SECONDS * rate_hz) :] if end else words
    peak = int(np.abs(voice).max(initial=0))
    if peak < QUIET_PEAK:
        raise CannotMeasure(
            "the microphone gave almost nothing: check that Windows lets apps use it"
        )
    return np.round(voice * min(sounds.FULL_SCALE / peak, MAX_VOICE_GAIN)).astype(np.int64)


def _say(link, words: np.ndarray, build: int, shift: int) -> int:
    """Play and wait until the speaker is done. Returns the gaps in the sound."""
    underruns = frame.play(link, words, build, shift)
    time.sleep(DRAIN_SECONDS)
    return underruns


def _voice(args) -> int:
    rate = sounds.SPEAKER_RATE_HZ
    reference = CIRCUITS[args.circuit][2]
    raw = OUT / "voice-raw.wav"
    beep = sounds.tone(BEEP_HZ, round(BEEP_SECONDS * rate), rate)
    plain = speaker_shift(args.volume_db, 1.0)
    with serial_board.open_board() as (link, build):  # the wire
        with sounds.recording(args.seconds + LEAD_SECONDS, rate, raw):
            time.sleep(0.3)
            frame.play(link, beep, build, plain)
            print(f"recording {args.seconds:g} s: speak after the beep", flush=True)
        _say(link, np.concatenate([beep, sounds.silence(beep.size), beep]), build, plain)
        voice = prepare_voice(sounds.read_wav(raw), rate)
        sounds.write_wav(OUT / "voice.wav", voice, rate)
        time.sleep(1.0)
        print("playing your voice as recorded", flush=True)
        gaps = _say(link, voice, build, plain)
    with serial_board.open_board(circuit_verilog(args.circuit, rate)) as (link, build):
        print(f"playing it through {args.circuit}", flush=True)
        gaps += _say(link, voice, build, speaker_shift(args.volume_db, reference))
    print(f"  gaps in the sound: {gaps}; the recording is {OUT / 'voice.wav'}")
    return EXIT_PASS if gaps == 0 else EXIT_FAIL


def _bode(args) -> int:
    name = args.circuit
    rate = sounds.MEASURE_RATE_HZ
    if name == THRU and not args.board:
        raise ValueError("the wire has nothing to measure without the board: add --board")
    reference = 1.0 if name == THRU else CIRCUITS[name][2]
    expected = None
    if name != THRU:
        net, node, _ = CIRCUITS[name]
        freqs = np.geomspace(bode.FREQUENCIES[0], bode.FREQUENCIES[-1], 160).round(1)
        expected = (freqs, bode.theory(net, node, freqs, reference))
    if args.board:
        with serial_board.open_board(circuit_verilog(name, rate)) as (link, build):
            print(f"build {build:08x}")
            points = bode.measure(
                lambda words: frame.process(link, words, build), reference=reference
            )
        label, stem = "実機", f"bode-{name}-board"
    else:
        points = bode.measure(bode.model_processor(net, node, TICKS), reference=reference)
        label, stem = "整数のモデル", f"bode-{name}"
    title = "素通し (PC と実機の往復)" if name == THRU else f"{name} (線は理論、○ は{label})"
    page = bode.write_figure(OUT, stem, title, points, label, expected)
    worst = max(abs(g) for g in bode.gain_db(points))
    print(f"{page}" + (f"  largest |gain| {worst:.4f} dB" if name == THRU else ""))
    if GRAPH_CLI.is_file():
        done = subprocess.run(
            ["node", str(GRAPH_CLI), "render", str(page), "--out", str(OUT)],
            capture_output=True,
            timeout=120,
        )
        if done.returncode != 0:
            raise ValueError(f"cannot draw {page}: {done.stderr.decode(errors='replace')[-500:]}")
        print(f"{page.with_suffix('.svg')}")
    return EXIT_PASS


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("sounds", help="write the test sounds as WAV files")
    check = commands.add_parser("check", help="test sounds through the board against the model")
    check.add_argument("--circuit", choices=[THRU, *CIRCUITS], default=THRU)
    check.add_argument("--sim", action="store_true", help="simulate instead of using the board")
    play = commands.add_parser("play", help="play a sound on the board's speaker")
    play.add_argument("sound", help="sweep, tones, silence or a sound file")
    play.add_argument(
        "--volume-db", type=float, default=DEFAULT_VOLUME_DB, help="default %(default)s"
    )
    play.add_argument("--circuit", choices=[THRU, *CIRCUITS], default=THRU)
    play.add_argument(
        "--verify", action="store_true", help="first compare every sample with the model"
    )
    voice = commands.add_parser("voice", help="record a voice and play it, plain and filtered")
    voice.add_argument("--seconds", type=float, default=VOICE_SECONDS, help="default %(default)s")
    voice.add_argument(
        "--volume-db", type=float, default=VOICE_VOLUME_DB, help="default %(default)s"
    )
    voice.add_argument("--circuit", choices=list(CIRCUITS), default="lc-low-pass-1k")
    plot = commands.add_parser("bode", help="gain and phase over the audio band")
    plot.add_argument("--circuit", choices=[THRU, *CIRCUITS], default="lc-low-pass-1k")
    plot.add_argument("--board", action="store_true", help="measure on the board")
    args = parser.parse_args(argv)
    run = {
        "sounds": lambda _: _write_sounds(),
        "check": _check,
        "play": _play,
        "voice": _voice,
        "bode": _bode,
    }
    try:
        return run[args.command](args)
    except (CannotMeasure, ValueError, FileNotFoundError) as e:
        print(f"{args.command}: cannot measure: {e}", file=sys.stderr)
    except Exception:  # not a verdict either: never exit with FAIL
        traceback.print_exc()
    return EXIT_CANNOT_MEASURE


if __name__ == "__main__":
    sys.exit(main())
