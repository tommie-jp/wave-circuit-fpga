"""The board replaced by iverilog: rtl/wave_serial.v with a circuit (or the wire,
rtl/wave_thru.v), fed by the testbench rtl/serial_tb.v over its ``rxd``."""

from __future__ import annotations

import subprocess
from collections.abc import Iterator, Sequence
from pathlib import Path

from .meter import CannotMeasure

RTL = Path(__file__).resolve().parents[1] / "rtl"
SOURCES = ("serial_tb.v", "serial_uart.v", "wave_serial.v")
WIRE = ("wave_thru.v",)
CIRCUIT_MODULES = ("wave_part.v", "wave_net.v", "wave_diode.v")  # what a wave_circuit is made of


class SimLink:
    """One :meth:`transfer` is one run of the simulation: the board starts from power-up.
    ``speaker`` then holds the samples the speaker took, zeros left out."""

    def __init__(self, work: Path, build: int, audio_clocks: int = 576, circuit: str | None = None):
        """``circuit`` is the Verilog of a wave_circuit; None is the wire."""
        self.work, self.build, self.audio_clocks = Path(work), build, audio_clocks
        self.circuit = circuit
        self.speaker: list[int] = []

    def transfer(self, requests: Sequence[bytes], reply_lengths: Sequence[int]) -> Iterator[bytes]:
        frames, replies, speaker = (self.work / n for n in ("frames.hex", "replies.hex", "spk.txt"))
        lines = []
        for sent, length in zip(requests, reply_lengths, strict=True):
            lines += [f"{len(sent):x}", f"{length:x}", *(f"{b:02x}" for b in sent)]
        frames.write_text("\n".join(lines) + "\n", encoding="ascii")
        program = self.work / "sim"
        sources = [RTL / name for name in SOURCES]
        if self.circuit is None:
            sources += [RTL / name for name in WIRE]
        else:
            generated = self.work / "wave_circuit.v"
            generated.write_text(self.circuit, encoding="utf-8")
            sources += [*(RTL / name for name in CIRCUIT_MODULES), generated]
        self._run(
            ["iverilog", "-g2012", f"-DHW_BUILD=32'h{self.build:08x}"]
            + [f"-DAUDIO_CLOCKS={self.audio_clocks}", "-o", str(program)]
            + [str(source) for source in sources]
        )
        self._run(
            ["vvp", "-N", str(program)]
            + [f"+frames={frames}", f"+replies={replies}", f"+speaker={speaker}"]
        )
        self.speaker = [int(x) for x in speaker.read_text(encoding="ascii").split()]
        answers = replies.read_text(encoding="ascii").split("--\n")[:-1]
        if len(answers) != len(requests):
            raise CannotMeasure("the simulation ended before the last frame")
        return iter([bytes(int(x, 16) for x in answer.split()) for answer in answers])

    def _run(self, command: list[str]) -> None:
        done = subprocess.run(command, capture_output=True, text=True, timeout=600)
        if done.returncode != 0:
            raise CannotMeasure(f"{command[0]} failed:\n{(done.stdout + done.stderr)[-2000:]}")
