"""Sound through the board over its USB serial (hwtest/audio.py), without a board.

The first half is pure Python: the frame format, the test sounds and the Bode
measurement. The second half simulates rtl/wave_serial.v with iverilog, with
rtl/wave_thru.v (output = input) in the place of a circuit.
"""

import queue
import shutil
import struct
import time
import zlib
from contextlib import contextmanager, nullcontext

import numpy as np
import pytest

from hwtest import audio, bode, circuits, frame, serial_sim, sounds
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


def words_of(requests: list[bytes]) -> np.ndarray:
    """The samples of requests to the board, one after another."""
    words = []
    for sent in requests:
        raw = np.frombuffer(sent[6:], np.uint8).reshape(-1, 3).astype(np.int32)
        value = raw[:, 0] | raw[:, 1] << 8 | raw[:, 2] << 16
        words.append(value - ((value >> 23) << 24))
    return np.concatenate(words)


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


def test_gain_request_carries_the_gain_times_256_as_its_one_sample():
    assert frame.gain_request(2.5) == b"\xa5\x5a\x03\x00\x01\x00\x80\x02\x00"


@pytest.mark.parametrize("gain", [-0.1, 256.0, float("nan")])
def test_gain_that_the_board_cannot_hold_is_refused(gain):
    with pytest.raises(ValueError, match="gain"):
        frame.gain_request(gain)


def test_amplified_rounds_to_the_nearest_and_stops_at_24_bits():
    assert frame.amplified([1, -1, 3, 1 << 22, -(1 << 23)], 2.5).tolist() == [
        3,  # 2.5: a half goes up
        -2,
        8,
        (1 << 23) - 1,
        -(1 << 23),
    ]


def test_gain_goes_out_before_the_next_block_and_only_when_it_changes():
    link = EchoLink()
    gains = iter([8.0, None, 2.0, None])
    words = np.arange(4)

    frame.play_with_gain(link, [words] * 4, BUILD, 5, lambda: next(gains))

    assert [s[2] for s in link.sent] == [3, 2, 2, 3, 2, 2]
    assert [s for s in link.sent if s[2] == frame.GAIN] == [
        frame.gain_request(8.0),
        frame.gain_request(2.0),
    ]
    # only the first block starts over; a change of the gain leaves the circuit running
    assert [s[3] for s in link.sent if s[2] == frame.PLAY] == [0x51, 0x50, 0x50, 0x50]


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


@needs_iverilog
def test_gain_multiplies_the_samples_until_it_is_set_again(tmp_path):
    words = np.array([0, 1, -1, 3, -3, 1 << 22, -(1 << 22), (1 << 23) - 1, -(1 << 23)])
    block = frame.request(frame.PROCESS, words, reset=True)  # starting over keeps the gain
    gains = [2.5, 0.0, frame.MAX_GAIN, 1.0]
    requests = [block]
    for gain in gains:
        requests += [frame.gain_request(gain), block, block]
    lengths = [frame.reply_length(s[2], 1 if s[2] == frame.GAIN else words.size) for s in requests]
    link = serial_sim.SimLink(tmp_path, BUILD)

    replies = [
        frame.parse_reply(data, sent, BUILD).words.tolist()
        for sent, data in zip(requests, link.transfer(requests, lengths), strict=True)
    ]

    assert replies[0] == words.tolist()  # 1 after power-up
    for i, gain in enumerate(gains):
        expected = frame.amplified(words, gain).tolist()
        assert replies[1 + 3 * i : 4 + 3 * i] == [[], expected, expected]


@needs_iverilog
def test_speaker_plays_on_while_the_gain_changes(tmp_path):
    words = np.arange(1, 101) * 64
    play = [frame.request(frame.PLAY, words, reset=i == 0) for i in range(3)]
    requests = [play[0], frame.gain_request(3.0), play[1], frame.gain_request(0.5), play[2]]
    lengths = [frame.reply_length(sent[2], 0) for sent in requests]
    link = serial_sim.SimLink(tmp_path, BUILD)

    answers = list(link.transfer(requests, lengths))

    assert frame.parse_reply(answers[-1], requests[-1], BUILD).underruns == 0
    assert link.speaker == [int(w * gain) >> 3 for gain in (1, 3, 0.5) for w in words]


# ---- a circuit in the place of the wire ----


@pytest.mark.parametrize(
    "asked, level, shift",
    [(-24.0, 1.0, 4), (-24.0, 0.5, 3), (0.0, 0.5, 0), (-24.0, 2.6, 5), (-24.0, 0.125, 1)],
)
def test_speaker_volume_makes_up_for_the_level_a_circuit_gives_out(asked, level, shift):
    assert audio.speaker_shift(asked, level) == shift


@needs_iverilog
def test_low_pass_on_the_simulated_board_matches_the_integer_model_bit_for_bit(tmp_path):
    rate = sounds.SPEAKER_RATE_HZ
    words = sounds.sweep(0.004, rate, low_hz=300.0, high_hz=8000.0)
    link = serial_sim.SimLink(tmp_path, BUILD, circuit=circuits.verilog("lc-low-pass-1k", rate))

    got = frame.process(link, words, BUILD, block=64)

    expected = circuits.expected("lc-low-pass-1k", words, rate)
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
    "asked, level, heard",
    [(-24.0, 1.0, -24.08), (-24.0, 0.5, -24.08), (-3.0, 1.0, 0.0), (0.0, 0.5, -6.02)],
)
def test_volume_shown_is_the_volume_heard(asked, level, heard):
    shift = audio.speaker_shift(asked, level)

    assert audio.heard_db(shift, level) == pytest.approx(heard, abs=0.01)


# ---- more sounds ----

RATE = sounds.SPEAKER_RATE_HZ


def harmonic(words: np.ndarray, freq_hz: float, rate_hz: int = RATE) -> float:
    """The amplitude of ``freq_hz`` in ``words``, in volts."""
    n = np.arange(len(words))
    return 2 * abs(np.mean(words * np.exp(-2j * np.pi * freq_hz * n / rate_hz))) / (1 << 20)


def test_square_wave_jumps_between_the_two_full_scales():
    words = sounds.square(200.0, RATE, RATE)

    assert sorted(set(words.tolist())) == [-sounds.FULL_SCALE, sounds.FULL_SCALE]
    assert np.count_nonzero(np.diff(words)) == pytest.approx(400, abs=2)


def test_noise_is_the_same_every_time_and_stays_in_full_scale():
    words = sounds.noise(10_000)

    assert words.tolist() == sounds.noise(10_000).tolist()
    assert -sounds.FULL_SCALE <= words.min() < -sounds.FULL_SCALE // 2
    assert sounds.FULL_SCALE // 2 < words.max() <= sounds.FULL_SCALE


def test_clicks_are_short_pulses_with_silence_between():
    words = sounds.clicks(3, RATE, gap_seconds=0.1)
    starts = np.flatnonzero(np.diff((words != 0).astype(int)) == 1)

    assert len(starts) == 3
    assert np.count_nonzero(words) == 3 * round(RATE / 2000)  # 0.5 ms each


def test_quiet_sound_has_a_tone_60_db_down_after_the_loud_one():
    words = sounds.quiet(RATE, part_seconds=0.1)
    part = round(0.1 * RATE)

    assert np.abs(words[:part]).max() > 0.99 * sounds.FULL_SCALE
    assert not words[part : 2 * part].any()
    assert np.abs(words[2 * part : 3 * part]).max() == sounds.FULL_SCALE >> 10
    assert not words[3 * part :].any()


def test_two_tones_and_the_scale_stay_in_full_scale():
    pair = sounds.two_tones(700.0, 1900.0, RATE, RATE)

    assert np.abs(pair).max() <= sounds.FULL_SCALE
    assert harmonic(pair, 700.0) == pytest.approx(harmonic(pair, 1900.0), rel=0.01)
    assert np.abs(sounds.scale(RATE)).max() <= sounds.FULL_SCALE


def test_modulated_carrier_has_the_sound_as_its_envelope():
    words = sounds.am(sounds.tone(500.0, RATE, RATE), 12_000.0, RATE, amplitude=1 << 21)

    assert np.abs(words).max() <= 1 << 21
    assert harmonic(words, 12_000.0) > 1.0  # the carrier, volts
    assert harmonic(words, 12_500.0) == pytest.approx(harmonic(words, 11_500.0), rel=0.01)
    assert harmonic(words, 500.0) < 0.01  # the sound itself is not in it


# ---- the circuits, in the integer model ----


@pytest.mark.parametrize("name", circuits.CIRCUITS)
def test_sustained_sounds_fit_the_registers_of_every_circuit(name):
    """The model refuses an answer the board would not give (a register overflowed)."""
    circuit = circuits.CIRCUITS[name]
    words = np.concatenate(
        [sounds.tone(1000.0, RATE // 10, RATE), sounds.square(200.0, RATE // 20, RATE)]
    )

    out = circuits.expected(name, circuit.input_words(words, RATE), RATE)

    assert np.abs(out).max() > 0


def test_high_pass_matches_theory():
    circuit = circuits.CIRCUITS["lc-high-pass-1k"]
    freqs = (500, 1000, 5000)
    process = bode.model_processor(circuit.net, circuit.node, ticks=32, fmt=circuit.fmt)

    points = bode.measure(process, freqs=freqs, reference=2.0)

    theory = bode.theory(circuit.net, circuit.node, freqs)
    assert np.allclose(bode.gain_db(points), 20 * np.log10(np.abs(theory)), atol=0.05)
    assert bode.gain_db(points)[0] < -29.0 and bode.gain_db(points)[2] > -0.1


def test_resonator_rings_after_a_click():
    circuit = circuits.CIRCUITS["resonator"]
    click = sounds.clicks(1, RATE, gap_seconds=0.1)

    out = circuits.expected("resonator", circuit.input_words(click, RATE), RATE)

    def peak(at: float) -> int:
        return int(np.abs(out[round(at * RATE) : round((at + 0.005) * RATE)]).max())

    start = sounds.CLICK_LEAD_SECONDS
    assert peak(start + 0.03) > 0.25 * peak(start)  # still ringing after 30 ms


def test_clipper_distorts_a_loud_sine_and_not_a_quiet_one():
    circuit = circuits.CIRCUITS["clipper"]

    def third(amplitude: int) -> float:
        words = sounds.tone(500.0, RATE // 10, RATE, amplitude)
        out = circuits.expected("clipper", circuit.input_words(words, RATE), RATE)
        return harmonic(out, 1500.0) / harmonic(out, 500.0)

    assert third(sounds.FULL_SCALE) > 0.15
    assert third(sounds.FULL_SCALE // 10) < 0.01


def test_detector_gets_the_sound_back_from_the_carrier():
    circuit = circuits.CIRCUITS["detector"]
    words = sounds.tone(500.0, RATE // 5, RATE)

    out = circuits.expected("detector", circuit.input_words(words, RATE), RATE)[RATE // 10 :]

    assert harmonic(out, 500.0) > 0.4
    assert harmonic(out, 12_000.0) < 0.03  # little of the carrier is left
    assert abs(out.mean()) / (1 << 20) < 0.01  # and no direct voltage


@needs_iverilog
@pytest.mark.parametrize("name", ["lc-high-pass-1k", "resonator", "clipper", "detector"])
def test_circuit_on_the_simulated_board_matches_the_integer_model_bit_for_bit(tmp_path, name):
    circuit = circuits.CIRCUITS[name]
    words = circuit.input_words(sounds.sweep(0.003, RATE, low_hz=300.0, high_hz=8000.0), RATE)
    link = serial_sim.SimLink(tmp_path, BUILD, circuit=circuits.verilog(name, RATE))

    got = frame.process(link, words, BUILD, block=64)

    assert got.tolist() == circuits.expected(name, words, RATE).tolist()


@needs_iverilog
def test_clipper_whose_gain_changes_on_the_way_matches_the_integer_model(tmp_path):
    """The circuit is not started over: its waves and states go on from the old gain."""
    sound = sounds.tone(500.0, 192, RATE)
    gains, parts = (8.0, 1.5, 32.0), np.split(sound, 3)
    requests = []
    for i, (gain, part) in enumerate(zip(gains, parts, strict=True)):
        requests += [frame.gain_request(gain), frame.request(frame.PROCESS, part, reset=i == 0)]
    lengths = [frame.reply_length(s[2], (len(s) - 6) // 3) for s in requests]
    link = serial_sim.SimLink(tmp_path, BUILD, circuit=circuits.verilog("clipper", RATE))

    answers = zip(requests, link.transfer(requests, lengths), strict=True)
    got = np.concatenate([frame.parse_reply(data, sent, BUILD).words for sent, data in answers])

    inputs = np.concatenate([frame.amplified(p, g) for g, p in zip(gains, parts, strict=True)])
    assert got.tolist() == circuits.expected("clipper", inputs, RATE).tolist()


# ---- the loudness of the speaker ----

# the sounds that bring the most out of each circuit, found over every test sound
LOUDEST = {
    "lc-low-pass-1k": lambda: sounds.square(333.0, RATE // 20, RATE),
    "lc-low-pass": lambda: sounds.square(1000.0, RATE // 40, RATE),
    "lc-high-pass-1k": lambda: sounds.noise(RATE // 20),
    "twin-t": lambda: sounds.noise(RATE // 20),
    "resonator": lambda: sounds.square(1000.0, RATE // 6, RATE),  # it builds up slowly
    "clipper": lambda: sounds.square(200.0, RATE // 50, RATE),
    "detector": lambda: sounds.square(200.0, RATE // 25, RATE),
}


def times_louder_than_asked(name: str, words: np.ndarray, level: float) -> float:
    """The peak at the speaker against a full-scale sound through the wire."""
    circuit = circuits.CIRCUITS[name]
    out = circuits.expected(name, circuit.input_words(words, RATE), RATE)
    turned = audio.speaker_shift(-24.0, level) - audio.volume_shift(-24.0)
    return float(np.abs(out).max()) / sounds.FULL_SCALE / 2.0**turned


@pytest.mark.parametrize("name", circuits.CIRCUITS)
def test_no_sound_plays_more_than_one_step_louder_than_asked(name):
    circuit = circuits.CIRCUITS[name]

    assert times_louder_than_asked(name, LOUDEST[name](), circuit.level) <= 2.0


@pytest.mark.parametrize("name", circuits.CIRCUITS)
def test_demo_sound_is_neither_louder_than_asked_nor_lost(name):
    circuit = circuits.CIRCUITS[name]
    words = audio.test_sounds(RATE)[circuit.demo][: RATE // 10]

    louder = times_louder_than_asked(name, words, circuit.level_for(circuit.demo))

    assert louder <= 2.0
    # the notch and the high-pass take the low notes away: the sweep starts silent
    if name not in ("lc-high-pass-1k",):
        assert louder >= 0.25


KNOBS = [name for name, circuit in circuits.CIRCUITS.items() if circuit.max_gain]


@pytest.mark.parametrize("name", KNOBS)
def test_gain_of_the_drive_gives_the_input_the_pc_used_to_make(name):
    circuit = circuits.CIRCUITS[name]
    words = sounds.noise(1000)

    amplified = frame.amplified(words, circuit.drive)

    assert amplified.tolist() == circuit.input_words(words, RATE).tolist()


@pytest.mark.parametrize("name", KNOBS)
def test_knob_turned_all_the_way_up_fits_the_registers_and_the_volume(name):
    circuit = circuits.CIRCUITS[name]
    turned = audio.speaker_shift(-24.0, circuit.level) - audio.volume_shift(-24.0)
    for words in (LOUDEST[name](), sounds.noise(RATE // 20)):
        inputs = frame.amplified(words, circuit.max_gain)

        out = circuits.expected(name, inputs, RATE)  # refuses an overflow

        assert np.abs(out).max() / sounds.FULL_SCALE / 2.0**turned <= 2.0


def test_level_of_the_demo_sound_is_only_for_that_sound():
    resonator = circuits.CIRCUITS["resonator"]

    assert resonator.level_for("clicks") == 0.125
    assert resonator.level_for("tones") == 8.0
    assert resonator.level_for("voice.wav") == 8.0


# ---- playing every circuit ----


def test_demo_plays_each_circuit_plain_and_then_through_it(monkeypatch, capsys):
    loaded = []

    @contextmanager
    def board(circuit=None):
        loaded.append(circuit)
        yield EchoLink(), BUILD

    monkeypatch.setattr(audio.serial_board, "open_board", board)
    monkeypatch.setattr(audio.time, "sleep", lambda seconds: None)

    assert audio.main(["demo"]) == audio.EXIT_PASS

    assert loaded[::2] == [None] * len(circuits.CIRCUITS)  # the wire first, each time
    assert loaded[1::2] == [circuits.verilog(name, RATE) for name in circuits.CIRCUITS]
    said = capsys.readouterr().out
    assert all(f"== {name}:" in said for name in circuits.CIRCUITS)


@pytest.mark.parametrize(
    "name, plain_turn, circuit_turn",  # halvings from the volume asked for
    [("resonator", 0, -3), ("detector", 3, 2), ("lc-low-pass-1k", 0, -1)],
)
def test_demo_sends_the_circuit_its_input_at_its_volume(
    monkeypatch, name, plain_turn, circuit_turn
):
    links = []

    @contextmanager
    def board(circuit=None):
        links.append(EchoLink())
        yield links[-1], BUILD

    monkeypatch.setattr(audio.serial_board, "open_board", board)
    monkeypatch.setattr(audio.time, "sleep", lambda seconds: None)

    assert audio.main(["demo", "--circuit", name]) == audio.EXIT_PASS

    circuit = circuits.CIRCUITS[name]
    sound = audio.test_sounds(RATE)[circuit.demo]
    plain, through = (link.sent for link in links)
    asked = audio.volume_shift(audio.DEFAULT_VOLUME_DB)
    assert {sent[3] >> 4 for sent in plain} == {asked + plain_turn}
    assert {sent[3] >> 4 for sent in through} == {asked + circuit_turn}
    assert words_of(through).tolist() == circuit.input_words(sound, RATE).tolist()


@pytest.mark.parametrize("sound, turn", [("clicks", -3), ("tones", 3)])
def test_play_turns_the_speaker_by_what_the_sound_can_bring_out(monkeypatch, sound, turn):
    link = EchoLink()

    monkeypatch.setattr(audio.serial_board, "open_board", lambda c=None: nullcontext((link, BUILD)))

    assert audio.main(["play", sound, "--circuit", "resonator"]) == audio.EXIT_PASS

    asked = audio.volume_shift(audio.DEFAULT_VOLUME_DB)
    assert {sent[3] >> 4 for sent in link.sent} == {asked + turn}


def test_demo_refuses_a_wrong_volume_before_the_board_is_touched(monkeypatch, capsys):
    def board(circuit=None):
        raise AssertionError("the board was opened")

    monkeypatch.setattr(audio.serial_board, "open_board", board)

    assert audio.main(["demo", "--volume-db", "3"]) == audio.EXIT_CANNOT_MEASURE
    assert "the volume is" in capsys.readouterr().err


# ---- the gain typed while a sound plays ----


def test_typed_gains_are_taken_and_anything_else_is_explained(capsys):
    gains = queue.Queue()

    audio._typed_gains(["2.5\n", "\n", "loud\n", "33\n", "nan\n", "0\n", "q\n", "7\n"], gains, 32.0)

    assert [gains.get() for _ in range(gains.qsize())] == [2.5, 0.0, None]
    assert capsys.readouterr().out.count("from 0 to 32") == 3


def test_knob_plays_the_sound_over_and_over_and_sends_the_typed_gain(monkeypatch, capsys):
    link = EchoLink()

    class Typing:
        """Types 3 after some blocks, and q some blocks later."""

        def __iter__(self):
            for blocks, text in ((5, "3\n"), (60, "q\n")):
                while len(link.sent) < blocks:
                    time.sleep(0.001)
                yield text

    monkeypatch.setattr(audio.sys, "stdin", Typing())
    monkeypatch.setattr(audio.serial_board, "open_board", lambda c=None: nullcontext((link, BUILD)))

    assert audio.main(["knob", "clicks"]) == audio.EXIT_PASS

    changes = [sent for sent in link.sent if sent[2] == frame.GAIN]
    assert changes == [frame.gain_request(8.0), frame.gain_request(3.0)]  # it starts at the drive
    assert link.sent[0] == changes[0]
    clicks = audio.test_sounds(RATE)["clicks"]
    played = words_of([sent for sent in link.sent if sent[2] == frame.PLAY])
    assert played.size > clicks.size  # it began again
    assert played.tolist() == np.resize(clicks, played.size).tolist()
    assert "gain 3" in capsys.readouterr().out
