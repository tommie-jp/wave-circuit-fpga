"""Sound through the board over its USB serial: test sounds, a comparison with the integer
model, the speaker, and Bode plots.

    python -m hwtest.audio sounds                       # the test sounds as WAV files
    python -m hwtest.audio check                        # the wire: every sound there and back
    python -m hwtest.audio check --circuit lc-low-pass-1k   # the circuit, bit for bit
    python -m hwtest.audio play sweep --circuit lc-low-pass-1k --verify   # to the speaker
    python -m hwtest.audio voice                        # record, then play it plain and filtered
    python -m hwtest.audio demo                         # every circuit in turn, by ear
    python -m hwtest.audio knob                         # type a gain while the clipper plays
    python -m hwtest.audio bode --circuit lc-low-pass-1k            # in the integer model
    python -m hwtest.audio bode --circuit lc-low-pass-1k --board    # on the board

``--circuit thru`` is a wire in the place of a circuit (rtl/wave_thru.v); the circuits are
in hwtest/circuits.py. ``play`` takes
the name of a test sound or a sound file. Files go to out/audio/. Exit code: 0 pass, 1
fail, 2 could not be measured. The board needs what hwtest/run.py needs, and pyserial.
"""

from __future__ import annotations

import argparse
import itertools
import math
import queue
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from . import bode, circuits, frame, serial_board, serial_sim, sounds
from .meter import CannotMeasure

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "out" / "audio"
GRAPH_CLI = REPO / "node_modules" / "graph-fence" / "dist" / "cli.cjs"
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
        "square": sounds.square(200.0, rate_hz, rate_hz),
        "noise": sounds.noise(rate_hz),
        "clicks": sounds.clicks(4, rate_hz),
        "two-tones": sounds.two_tones(700.0, 1900.0, rate_hz, rate_hz),
        "scale": sounds.scale(rate_hz),
        "quiet": sounds.quiet(rate_hz),
    }


def check_sounds(rate_hz: int) -> dict[str, np.ndarray]:
    """A short sound of every kind for a circuit: its model takes minutes over long ones."""
    count = rate_hz // 4
    return {
        "sweep": sounds.sweep(0.5, rate_hz),
        "square": sounds.square(200.0, count, rate_hz),
        "noise": sounds.noise(count),
        "clicks": sounds.clicks(2, rate_hz, gap_seconds=0.1),
        "two-tones": sounds.two_tones(700.0, 1900.0, count, rate_hz),
        "scale": sounds.scale(rate_hz, note_seconds=0.05),
        "quiet": sounds.quiet(rate_hz, part_seconds=0.05),
    }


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


def _compare(link, build: int, name: str, inputs: np.ndarray, rate_hz: int) -> tuple:
    """(outputs of the board, how many differ from the integer model, seconds taken)."""
    expected = inputs if name == THRU else circuits.expected(name, inputs, rate_hz)
    start = time.monotonic()
    got = frame.process(link, inputs, build)
    return got, int(np.count_nonzero(got != expected)), time.monotonic() - start


def _verilog(name: str, rate_hz: int) -> str | None:
    return None if name == THRU else circuits.verilog(name, rate_hz)


def _check(args) -> int:
    rate = args.rate
    circuit = circuits.CIRCUITS.get(args.circuit)  # None for the wire
    if circuit is None:
        signals = test_sounds(rate)
        # every bit of a word, which no sound at 0.25 V reaches
        signals["random-24-bit"] = np.random.default_rng(1).integers(-(1 << 23), 1 << 23, 48_000)
    else:
        signals = check_sounds(rate)
    if args.sim:  # a simulation is slow: the first samples that are not silence
        signals = {
            name: words[np.argmax(words != 0) :][:SIM_SAMPLES] for name, words in signals.items()
        }
    failed = 0
    with _link(args.sim, _verilog(args.circuit, rate)) as (link, build):
        print(f"build {build:08x}: {args.circuit}" + (" (simulation)" if args.sim else ""))
        for name, words in signals.items():
            inputs = words if circuit is None else circuit.input_words(words, rate)
            got, wrong, seconds = _compare(link, build, args.circuit, inputs, rate)
            failed += wrong
            speed = "" if args.sim else f", {words.size / seconds / 1000:.1f} k samples/s"
            print(
                f"  {'ok' if wrong == 0 else 'NG'}  {name}: {words.size} samples, "
                f"{wrong} differ ({seconds:.1f} s{speed})"
            )
            if name == "sweep":
                kind = "-sim" if args.sim else ""
                level = 1.0 if circuit is None else circuit.level
                sounds.write_wav(OUT / f"{args.circuit}-sweep{kind}.wav", got / level, rate)
    print("PASS" if failed == 0 else "FAIL")
    return EXIT_PASS if failed == 0 else EXIT_FAIL


def volume_shift(volume_db: float) -> int:
    """The halvings of the speaker's volume nearest to ``volume_db``."""
    if not -DB_PER_SHIFT * frame.MAX_VOLUME_SHIFT <= volume_db <= 0.0:
        raise ValueError(f"the volume is -{DB_PER_SHIFT * frame.MAX_VOLUME_SHIFT:.0f} to 0 dB")
    return round(-volume_db / DB_PER_SHIFT)


def speaker_shift(volume_db: float, level: float) -> int:
    """The shift the board takes for something that gives ``level`` full scales for a
    full-scale sound, so that it is heard as loud as the wire."""
    shift = volume_shift(volume_db) + round(math.log2(level))
    return min(max(shift, 0), frame.MAX_VOLUME_SHIFT)


def speaker_words(name: str) -> np.ndarray:
    """A test sound by its name, or a sound file."""
    built_in = test_sounds(sounds.SPEAKER_RATE_HZ)
    if name in built_in:
        return built_in[name]
    words = sounds.read_sound(Path(name), sounds.SPEAKER_RATE_HZ)
    if words.size == 0:
        raise ValueError(f"{name}: no samples in it")
    return words


def heard_db(shift: int, level: float) -> float:
    """How loud it comes out of the speaker against the wire at full volume: the volume
    moves in steps of 6 dB and cannot go above the shift 0."""
    return -DB_PER_SHIFT * (shift - round(math.log2(level))) + 0.0


def _play(args) -> int:
    circuit = circuits.CIRCUITS.get(args.circuit)  # None for the wire
    level = 1.0 if circuit is None else circuit.level_for(args.sound)
    shift = speaker_shift(args.volume_db, level)
    words = speaker_words(args.sound)
    rate = sounds.SPEAKER_RATE_HZ
    inputs = words if circuit is None else circuit.input_words(words, rate)
    with serial_board.open_board(_verilog(args.circuit, rate)) as (link, build):
        seconds = words.size / rate
        print(
            f"build {build:08x}: {args.sound} through {args.circuit}, {seconds:.1f} s "
            f"at {heard_db(shift, level):.0f} dB"
        )
        if args.verify:
            got, wrong, _ = _compare(link, build, args.circuit, inputs, rate)
            sounds.write_wav(OUT / f"{args.circuit}-played.wav", got / level, rate)
            print(
                f"  {'ok' if wrong == 0 else 'NG'}  {words.size} samples, {wrong} differ "
                "from the integer model"
            )
            if wrong:
                return EXIT_FAIL
        start = time.monotonic()
        underruns = frame.play(link, inputs, build, shift)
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
    circuit = circuits.CIRCUITS[args.circuit]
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
    with serial_board.open_board(circuits.verilog(args.circuit, rate)) as (link, build):
        print(f"playing it through {args.circuit}", flush=True)
        inputs = circuit.input_words(voice, rate)
        gaps += _say(link, inputs, build, speaker_shift(args.volume_db, circuit.level))
    print(f"  gaps in the sound: {gaps}; the recording is {OUT / 'voice.wav'}")
    return EXIT_PASS if gaps == 0 else EXIT_FAIL


def _demo(args) -> int:
    """Every circuit in turn: its test sound as it is, then through the circuit."""
    rate = sounds.SPEAKER_RATE_HZ
    volume_shift(args.volume_db)  # a wrong volume is refused before the board is written
    names = [args.circuit] if args.circuit else list(circuits.CIRCUITS)
    gaps = 0
    for name in names:
        circuit = circuits.CIRCUITS[name]
        sound = test_sounds(rate)[circuit.demo]
        inputs = circuit.input_words(sound, rate)
        print(f"== {name}: {circuit.title} ({circuit.demo})", flush=True)
        with serial_board.open_board() as (link, build):  # the wire
            if circuit.carrier_hz:  # what a radio receives: the carrier with the sound on it
                print("  the carrier as it is", flush=True)
                gaps += _say(link, inputs, build, speaker_shift(args.volume_db, circuit.drive))
            else:
                print("  as it is", flush=True)
                gaps += _say(link, sound, build, speaker_shift(args.volume_db, 1.0))
        with serial_board.open_board(circuits.verilog(name, rate)) as (link, build):
            print("  through the circuit", flush=True)
            level = circuit.level_for(circuit.demo)
            gaps += _say(link, inputs, build, speaker_shift(args.volume_db, level))
    print(f"  gaps in the sound: {gaps}")
    return EXIT_PASS if gaps == 0 else EXIT_FAIL


def _typed_gains(lines, gains: queue.Queue, max_gain: float) -> None:
    """Put every gain that is typed into ``gains``, and None at `q` or the end."""
    for line in lines:
        text = line.strip()
        if text in ("q", "quit"):
            break
        try:
            gain = float(text)
        except ValueError:
            gain = math.nan
        if 0.0 <= gain <= max_gain:
            gains.put(gain)
        elif text:
            print(f"  a gain is a number from 0 to {max_gain:g}; q ends", flush=True)
    gains.put(None)


def _knob(args) -> int:
    """Play a sound over and over; a gain typed meanwhile goes to the board."""
    rate = sounds.SPEAKER_RATE_HZ
    circuit = circuits.CIRCUITS[args.circuit]
    shift = speaker_shift(args.volume_db, circuit.level)
    words = speaker_words(args.sound)  # as it is: the board multiplies it
    gains: queue.Queue = queue.Queue()
    gains.put(circuit.drive)
    ended = False

    def new_gain() -> float | None:
        nonlocal ended
        newest = None
        while not gains.empty():
            gain = gains.get()
            if gain is None:
                ended = True
            else:
                newest = gain
        if newest is not None:
            print(f"  gain {newest:g}", flush=True)
        return newest

    def blocks() -> Iterator[np.ndarray]:
        starts = range(0, words.size, frame.MAX_BLOCK)
        for at in itertools.cycle(starts):
            if ended:
                return
            yield words[at : at + frame.MAX_BLOCK]

    with serial_board.open_board(circuits.verilog(args.circuit, rate)) as (link, build):
        print(
            f"build {build:08x}: {args.sound} through {args.circuit}, over and over. "
            f"Type a gain from 0 to {circuit.max_gain:g} and Enter; q ends",
            flush=True,
        )
        reader = threading.Thread(
            target=_typed_gains, args=(sys.stdin, gains, circuit.max_gain), daemon=True
        )
        reader.start()
        underruns = frame.play_with_gain(link, blocks(), build, shift, new_gain)
        time.sleep(DRAIN_SECONDS)
    print(f"  gaps in the sound: {underruns}")
    return EXIT_PASS if underruns == 0 else EXIT_FAIL


def _bode(args) -> int:
    name = args.circuit
    rate = sounds.MEASURE_RATE_HZ
    if name == THRU and not args.board:
        raise ValueError("the wire has nothing to measure without the board: add --board")
    circuit = circuits.CIRCUITS.get(name)  # None for the wire
    reference = 1.0 if circuit is None else circuit.reference
    drive = 1.0 if circuit is None else circuit.drive
    amplitude = round(sounds.FULL_SCALE * drive)
    expected = None
    if circuit is not None:
        freqs = np.geomspace(bode.FREQUENCIES[0], bode.FREQUENCIES[-1], 160).round(1)
        expected = (freqs, bode.theory(circuit.net, circuit.node, freqs, reference))
    if args.board:
        with serial_board.open_board(_verilog(name, rate)) as (link, build):
            print(f"build {build:08x}")
            points = bode.measure(
                lambda words: frame.process(link, words, build),
                reference=reference,
                amplitude=amplitude,
            )
        label, stem = "実機", f"bode-{name}-board"
    else:
        process = bode.model_processor(circuit.net, circuit.node, circuits.TICKS, fmt=circuit.fmt)
        points = bode.measure(process, reference=reference, amplitude=amplitude)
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
    check.add_argument("--circuit", choices=[THRU, *circuits.CIRCUITS], default=THRU)
    check.add_argument("--sim", action="store_true", help="simulate instead of using the board")
    check.add_argument(
        "--rate",
        type=int,
        choices=[sounds.MEASURE_RATE_HZ, sounds.SPEAKER_RATE_HZ],
        default=sounds.MEASURE_RATE_HZ,
        help="samples a second of the circuit: %(default)s measures, the speaker takes 46875",
    )
    play = commands.add_parser("play", help="play a sound on the board's speaker")
    play.add_argument("sound", help="a test sound (sweep, square, clicks, ...) or a sound file")
    play.add_argument(
        "--volume-db", type=float, default=DEFAULT_VOLUME_DB, help="default %(default)s"
    )
    play.add_argument("--circuit", choices=[THRU, *circuits.CIRCUITS], default=THRU)
    play.add_argument(
        "--verify", action="store_true", help="first compare every sample with the model"
    )
    voice = commands.add_parser("voice", help="record a voice and play it, plain and filtered")
    voice.add_argument("--seconds", type=float, default=VOICE_SECONDS, help="default %(default)s")
    voice.add_argument(
        "--volume-db", type=float, default=VOICE_VOLUME_DB, help="default %(default)s"
    )
    voice.add_argument("--circuit", choices=list(circuits.CIRCUITS), default="lc-low-pass-1k")
    demo = commands.add_parser("demo", help="every circuit in turn, plain and through it")
    demo.add_argument("--circuit", choices=list(circuits.CIRCUITS), help="only this one")
    demo.add_argument(
        "--volume-db", type=float, default=DEFAULT_VOLUME_DB, help="default %(default)s"
    )
    knob = commands.add_parser("knob", help="change the gain while a sound plays")
    knob.add_argument("sound", nargs="?", default="scale", help="as for play; default %(default)s")
    turned = [n for n, c in circuits.CIRCUITS.items() if c.max_gain]
    knob.add_argument("--circuit", choices=turned, default=turned[0])
    knob.add_argument(
        "--volume-db", type=float, default=DEFAULT_VOLUME_DB, help="default %(default)s"
    )
    plot = commands.add_parser("bode", help="gain and phase over the audio band")
    linear = [n for n, c in circuits.CIRCUITS.items() if c.reference is not None]
    plot.add_argument("--circuit", choices=[THRU, *linear], default="lc-low-pass-1k")
    plot.add_argument("--board", action="store_true", help="measure on the board")
    args = parser.parse_args(argv)
    run = {
        "sounds": lambda _: _write_sounds(),
        "check": _check,
        "play": _play,
        "voice": _voice,
        "demo": _demo,
        "knob": _knob,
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
