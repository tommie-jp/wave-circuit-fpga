"""Sound through the board over its USB serial (hwtest/audio.py), without a board.

The first half is pure Python: the frame format, the test sounds and the Bode
measurement. The second half simulates rtl/wave_serial.v with iverilog, with
rtl/wave_thru.v (output = input) in the place of a circuit.
"""

import shutil
import struct
import zlib
from contextlib import nullcontext

import numpy as np
import pytest

from hwtest import audio, bode, frame, serial_sim, sounds
from hwtest.meter import CannotMeasure
from wavesim.netlist import LC_LOWPASS_1K

BUILD = 0x1234ABCD
needs_iverilog = pytest.mark.skipif(shutil.which("iverilog") is None, reason="needs iverilog")


def reply_bytes(sent: bytes, words=(), underruns=0, build=BUILD) -> bytes:
    """What a healthy board answers to ``sent``."""
    cmd, options, count = struct.unpack("<BBH", sent[2:6])
    data = np.asarray(words, "<i4").tobytes()
    header = struct.pack(
        "<2sBBHIHI",
        b"\x5a\xa5",
        cmd,
        options,
        len(words),
        build,
        underruns,
        zlib.crc32(sent[6:]),
    )
    return header + data + struct.pack("<I", zlib.crc32(data))


# ---- the frame format ----


def test_request_carries_each_sample_as_three_bytes():
    sent = frame.request(frame.PROCESS, np.array([1, -1]), reset=True)

    assert sent == b"\xa5\x5a\x01\x01\x02\x00\x01\x00\x00\xff\xff\xff"


def test_play_request_carries_the_volume():
    sent = frame.request(frame.PLAY, np.array([0]), volume_shift=4)

    assert sent[2:4] == bytes([frame.PLAY, 0x40])


def test_request_refuses_a_sample_that_does_not_fit_24_bits():
    with pytest.raises(ValueError, match="24 bits"):
        frame.request(frame.PROCESS, np.array([1 << 23]))


def test_reply_gives_the_output_words():
    sent = frame.request(frame.PROCESS, np.array([5, -5]))

    reply = frame.parse_reply(reply_bytes(sent, [5, -70_000_000]), sent, BUILD)

    assert reply.words.tolist() == [5, -70_000_000]


@pytest.mark.parametrize(
    "damage, message",
    [
        (lambda b: b[:-1], "bytes"),
        (lambda b: b"\0" + b[1:], "header"),
        (lambda b: b[:12] + bytes([b[12] ^ 1]) + b[13:], "on the way to the board"),
        (lambda b: b[:-5] + bytes([b[-5] ^ 1]) + b[-4:], "on the way back"),
    ],
)
def test_damaged_reply_is_not_a_measurement(damage, message):
    sent = frame.request(frame.PROCESS, np.array([5, -5]))

    with pytest.raises(CannotMeasure, match=message):
        frame.parse_reply(damage(reply_bytes(sent, [5, -5])), sent, BUILD)


def test_reply_of_another_circuit_is_not_a_measurement():
    sent = frame.request(frame.PROCESS, np.array([5]))

    with pytest.raises(CannotMeasure, match="another circuit"):
        frame.parse_reply(reply_bytes(sent, [5], build=1), sent, BUILD)


def test_reply_to_damaged_options_is_not_a_measurement():
    sent = frame.request(frame.PLAY, np.array([0]), volume_shift=4)
    heard = sent[:3] + b"\x00" + sent[4:]  # what the board got: the loudest volume

    with pytest.raises(CannotMeasure, match="options"):
        frame.parse_reply(reply_bytes(heard), sent, BUILD)


class EchoLink:
    """A board in Python: every block comes back unchanged."""

    def __init__(self):
        self.sent = []

    def transfer(self, requests, reply_lengths):
        for sent, length in zip(requests, reply_lengths, strict=True):
            self.sent.append(sent)
            cmd, _, count = struct.unpack("<BBH", sent[2:6])
            raw = np.frombuffer(sent[6:], np.uint8).reshape(count, 3).astype(np.int32)
            words = raw[:, 0] | raw[:, 1] << 8 | raw[:, 2] << 16
            words = words - ((words >> 23) << 24)
            answer = reply_bytes(sent, words if cmd == frame.PROCESS else ())
            assert len(answer) == length
            yield answer


def test_process_splits_into_blocks_and_resets_only_before_the_first():
    link = EchoLink()
    words = np.arange(-25, 25)

    got = frame.process(link, words, BUILD, block=20)

    assert got.tolist() == words.tolist()
    assert [sent[3] & 1 for sent in link.sent] == [1, 0, 0]


def test_play_sends_every_sample_and_reports_underruns():
    link = EchoLink()

    underruns = frame.play(link, np.arange(5000), BUILD, volume_shift=4, block=2048)

    assert underruns == 0
    assert [struct.unpack("<H", s[4:6])[0] for s in link.sent] == [2048, 2048, 904]


# ---- the test sounds ----


def test_tone_is_a_quarter_volt_sine_by_default():
    words = sounds.tone(1000.0, 48, 48_000)

    assert words[0] == 0
    assert words[12] == sounds.FULL_SCALE == 1 << 18
    assert words[36] == -sounds.FULL_SCALE


def test_sweep_starts_low_and_ends_high():
    words = sounds.sweep(1.0, 48_000, low_hz=20.0, high_hz=20_000.0)

    crossings = lambda part: np.count_nonzero(np.diff(np.signbit(part).astype(int)))  # noqa: E731
    assert words.size == 48_000
    assert np.abs(words).max() <= sounds.FULL_SCALE
    assert crossings(words[:4800]) < 10 < 1000 < crossings(words[-4800:])


def test_wav_round_trip_keeps_16_bits(tmp_path):
    words = np.array([0, 8, -8, sounds.FULL_SCALE, -sounds.FULL_SCALE])

    sounds.write_wav(tmp_path / "a.wav", words, 48_000)

    # the largest 16-bit sample is one step short of full scale
    assert sounds.read_wav(tmp_path / "a.wav").tolist() == [0, 8, -8, 8 * 32767, -sounds.FULL_SCALE]


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_any_sound_file_is_resampled_to_the_rate_of_the_speaker(tmp_path):
    sounds.write_wav(tmp_path / "a.wav", sounds.tone(1000.0, 48_000, 48_000), 48_000)

    words = sounds.read_sound(tmp_path / "a.wav", 46_875)

    assert abs(words.size - 46_875) <= 2
    assert abs(int(np.abs(words).max()) - sounds.FULL_SCALE) < sounds.FULL_SCALE // 50


def test_missing_sound_file_says_so(tmp_path):
    with pytest.raises(FileNotFoundError):
        sounds.read_sound(tmp_path / "none.wav", 46_875)


# ---- the Bode measurement ----


def test_bode_of_a_wire_is_0_db_and_0_degrees():
    points = bode.measure(lambda words: words.copy(), freqs=(100, 1000, 10_000))

    assert np.allclose(bode.gain_db(points), 0.0, atol=1e-3)
    assert np.allclose(bode.phase_deg(points), 0.0, atol=1e-2)


def test_bode_of_the_1_khz_low_pass_in_the_integer_model_matches_theory():
    freqs = (100, 1000, 3000)
    process = bode.model_processor(LC_LOWPASS_1K, 3, ticks=32)

    points = bode.measure(process, freqs=freqs, reference=2.0)

    theory = bode.theory(LC_LOWPASS_1K, 3, freqs)
    assert np.allclose(bode.gain_db(points), 20 * np.log10(np.abs(theory)), atol=0.05)
    assert bode.gain_db(points)[1] == pytest.approx(-3.05, abs=0.05)
    assert bode.gain_db(points)[2] == pytest.approx(-48.3, abs=0.1)


def test_bode_figure_is_a_graph_fence_with_its_numbers_beside_it(tmp_path):
    points = bode.measure(lambda words: words.copy(), freqs=(100, 1000))

    page = bode.write_figure(tmp_path, "wire", "素通し", points, label="整数のモデル")

    text = page.read_text(encoding="utf-8")
    assert "```graph" in text and "data: wire.csv 整数のモデル" in text
    assert (tmp_path / "wire.csv").read_text(encoding="utf-8").splitlines()[1].startswith("100,")


# ---- the Verilog that goes onto the board ----


@needs_iverilog
def test_every_sample_comes_back_from_the_simulated_board(tmp_path):
    words = np.array([0, 1, -1, (1 << 23) - 1, -(1 << 23), 123_456, -654_321] * 6)
    link = serial_sim.SimLink(tmp_path, BUILD)

    got = frame.process(link, words, BUILD, block=16)

    assert got.tolist() == words.tolist()


@needs_iverilog
def test_board_drops_a_cut_off_frame_and_takes_the_next(tmp_path):
    cut_off = frame.request(frame.PROCESS, np.arange(10), reset=True)[:-7]
    whole = frame.request(frame.PROCESS, np.array([42, -42]), reset=True)
    link = serial_sim.SimLink(tmp_path, BUILD)

    answers = list(link.transfer([cut_off, whole], [0, frame.reply_length(frame.PROCESS, 2)]))

    assert answers[0] == b""
    assert frame.parse_reply(answers[1], whole, BUILD).words.tolist() == [42, -42]


@needs_iverilog
def test_speaker_gets_every_sample_in_order_without_a_gap(tmp_path):
    words = np.arange(1, 201) * 640  # 16-bit sample = word / 8 / 2^volume
    link = serial_sim.SimLink(tmp_path, BUILD)

    underruns = frame.play(link, words, BUILD, volume_shift=1, block=50)

    assert underruns == 0
    assert link.speaker == [int(w) >> 4 for w in words]


@needs_iverilog
def test_a_speaker_faster_than_the_line_reports_its_gaps(tmp_path):
    link = serial_sim.SimLink(tmp_path, BUILD, audio_clocks=100)

    underruns = frame.play(link, np.arange(1, 201) * 640, BUILD, volume_shift=1, block=50)

    assert underruns >= 1


@needs_iverilog
def test_speaker_sample_stops_at_the_limit_of_16_bits(tmp_path):
    words = np.array([(1 << 23) - 1, -(1 << 23)] * 8)
    link = serial_sim.SimLink(tmp_path, BUILD)

    frame.play(link, words, BUILD, volume_shift=0, block=16)

    assert link.speaker == [32767, -32768] * 8


# ---- a circuit in the place of the wire ----


def test_speaker_is_one_step_louder_for_a_circuit_that_halves_the_voltage():
    assert audio.speaker_shift(-24.0, reference=1.0) == 4
    assert audio.speaker_shift(-24.0, reference=2.0) == 3
    assert audio.speaker_shift(0.0, reference=2.0) == 0  # it cannot go louder than that


@needs_iverilog
def test_low_pass_on_the_simulated_board_matches_the_integer_model_bit_for_bit(tmp_path):
    rate = sounds.SPEAKER_RATE_HZ
    words = sounds.sweep(0.004, rate, low_hz=300.0, high_hz=8000.0)
    link = serial_sim.SimLink(
        tmp_path, BUILD, circuit=audio.circuit_verilog("lc-low-pass-1k", rate)
    )

    got = frame.process(link, words, BUILD, block=64)

    expected = audio.expected_outputs("lc-low-pass-1k", words, rate)
    assert got.tolist() == expected.tolist()
    assert np.abs(expected).max() > sounds.FULL_SCALE // 4  # the circuit did something
    assert expected.tolist() != words.tolist()


# ---- a recorded voice ----


def recording_of(*parts: tuple[float, float, int]) -> np.ndarray:
    """A recording: (seconds, frequency or 0 for silence, amplitude) one after another."""
    rate = sounds.SPEAKER_RATE_HZ
    return np.concatenate(
        [
            sounds.tone(hz, round(seconds * rate), rate, amplitude)
            for seconds, hz, amplitude in parts
        ]
    )


@pytest.mark.parametrize("late", [0.0, 0.1, 0.25])  # the recorder starts late by this much
def test_recorded_voice_loses_the_beep_but_not_its_first_sound(late):
    rate = sounds.SPEAKER_RATE_HZ
    words = recording_of((0.4 - late, 0, 0), (0.15, 1000, 8000), (0.1, 0, 0), (1.0, 300, 20_000))

    voice = audio.prepare_voice(words, rate)

    assert rate <= voice.size <= rate + round(0.1 * rate)
    assert not voice[: voice.size - rate].any()  # nothing of the beep
    assert np.abs(voice).max() == sounds.FULL_SCALE  # loud enough


def test_recording_that_did_not_hear_the_beep_keeps_its_start():
    words = recording_of((0.1, 0, 0), (1.0, 300, 20_000))

    assert audio.prepare_voice(words, sounds.SPEAKER_RATE_HZ).size == words.size


@pytest.mark.parametrize(
    "parts", [[(2.0, 0, 0)], [(0.2, 0, 0), (0.15, 1000, 8000), (1.5, 0, 0)]], ids=["silent", "beep"]
)
def test_recording_without_a_voice_is_refused(parts):
    with pytest.raises(CannotMeasure, match="microphone"):
        audio.prepare_voice(recording_of(*parts), sounds.SPEAKER_RATE_HZ)


def test_recorder_is_stopped_when_the_board_fails(monkeypatch, tmp_path):
    class Recorder:
        killed = False

        def poll(self):
            return -9 if self.killed else None

        def kill(self):
            self.killed = True

        def communicate(self, timeout=None):
            return b"", b""

    recorder = Recorder()
    monkeypatch.setattr(sounds.subprocess, "Popen", lambda *args, **kwargs: recorder)

    with pytest.raises(RuntimeError), sounds.recording(8.0, 46_875, tmp_path / "a.wav"):
        raise RuntimeError("the board went away")

    assert recorder.killed


@pytest.mark.parametrize("code", [0, 1])
def test_recorder_that_failed_says_why(monkeypatch, tmp_path, code):
    class Recorder:
        returncode = code

        def poll(self):
            return code

        def communicate(self, timeout=None):
            return b"", b"no such device"

    monkeypatch.setattr(sounds.subprocess, "Popen", lambda *args, **kwargs: Recorder())
    expected = pytest.raises(ValueError, match="no such device") if code else nullcontext()

    with expected, sounds.recording(8.0, 46_875, tmp_path / "a.wav"):
        pass


# ---- the speaker ----


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_sound_without_a_sample_is_refused(tmp_path):
    sounds.write_wav(tmp_path / "empty.wav", sounds.silence(0), 46_875)

    with pytest.raises(ValueError, match="no samples"):
        audio.speaker_words(str(tmp_path / "empty.wav"))


@pytest.mark.parametrize(
    "asked, reference, heard",
    [(-24.0, 1.0, -24.08), (-24.0, 2.0, -24.08), (-3.0, 1.0, 0.0), (0.0, 2.0, -6.02)],
)
def test_volume_shown_is_the_volume_heard(asked, reference, heard):
    shift = audio.speaker_shift(asked, reference)

    assert audio.heard_db(shift, reference) == pytest.approx(heard, abs=0.01)
