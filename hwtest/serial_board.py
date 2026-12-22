"""rtl/wave_serial.v on the Tang Nano 20K: build, write to SRAM, and talk over the USB
serial. The build, the load and the lock of the board are those of
tommie-circuit-workbook (see hwtest/workbook.py), and so is the I2S transmitter."""

from __future__ import annotations

import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from . import frame
from .meter import CannotMeasure
from .serial_sim import CIRCUIT_MODULES, WIRE
from .workbook import ENV, find_workbook, load_tools

REPO = Path(__file__).resolve().parents[1]
RTL = REPO / "rtl"
I2S_TX = Path("06-fpga/15-tang-nano/sim/10-i2s-audio-i2s.v")  # in the workbook
BAUD = 2_000_000  # 27 MHz / 13.5, exact
PING_TRIES = 3
CASE_ID = "wm-uart"

TOP = """// Written by hwtest/serial_board.py. Do not edit.
`timescale 1ns / 1ps
`default_nettype none
`ifndef HW_BUILD
`define HW_BUILD 32'd0
`endif

module hw_top (
    input  wire clk,
    input  wire rxd,
    output wire txd,
    output wire led_n,      // LED0, blinking while samples leave
    output wire pa_en, bclk, lrclk, din
);
    wire rst, start, done, led, tick, audio_on;
    wire signed [23:0] source;
    wire signed [26:0] out;
    wire signed [15:0] audio;

    wave_serial #(.BUILD(`HW_BUILD)) u_serial (
        .clk(clk), .rxd(rxd), .txd(txd),
        .rst(rst), .start(start), .source(source), .done(done), .out(out),
        .audio_tick(tick), .audio(audio), .audio_on(audio_on), .led(led)
    );
    wave_circuit u_circuit (
        .clk(clk), .rst(rst), .start(start), .source(source), .done(done), .out(out)
    );
    i2s_tx u_i2s (.clk(clk), .left(audio), .right(audio),
                  .bclk(bclk), .lrclk(lrclk), .din(din), .tick(tick));
    assign pa_en = audio_on;
    assign led_n = !led;
endmodule

`default_nettype wire
"""


def board_case(workbook: Path, circuit: str | None = None) -> SimpleNamespace:
    """What ``hw.build`` of the workbook asks of a case. ``circuit`` is the Verilog of a
    linear wave_circuit; None puts the wire in its place."""
    files = ("serial_uart.v", "wave_serial.v", *(WIRE if circuit is None else CIRCUIT_MODULES))
    external = {"top.v": TOP} if circuit is None else {"wave_circuit.v": circuit, "top.v": TOP}
    return SimpleNamespace(
        ID=CASE_ID,
        VERILOG=[*(str(RTL / name) for name in files), str(workbook / I2S_TX)],
        CST=[str(RTL / "serial.cst")],
        FREQ=27,
        external=lambda: external,
    )


class SerialLink:
    def __init__(self, port):
        self.port = port  # an open serial.Serial

    def transfer(self, requests: Sequence[bytes], reply_lengths: Sequence[int]) -> Iterator[bytes]:
        """One block at a time: the reply is read before the next block is sent."""
        for sent, length in zip(requests, reply_lengths, strict=True):
            self.port.reset_input_buffer()
            self.port.timeout = 2.0 + 10.0 * (len(sent) + length) / BAUD
            self.port.write(sent)
            yield self.port.read(length)


def _ping(link: SerialLink, build: int) -> None:
    """Make sure the circuit just written is the one answering."""
    empty = np.empty(0, np.int64)
    for attempt in range(PING_TRIES):
        time.sleep(0.2)  # the UART of the BL616 comes back after the load
        try:
            frame.process_block(link, frame.request(frame.PROCESS, empty), build)
            return
        except CannotMeasure:
            if attempt == PING_TRIES - 1:
                raise


@contextmanager
def open_board(circuit: str | None = None) -> Iterator[tuple[SerialLink, int]]:
    """Build, write to SRAM and open the port. Yields (link, build mark)."""
    root = find_workbook()
    if root is None:
        raise CannotMeasure(f"set {ENV} to a checkout of tommie-circuit-workbook")
    hw, _ = load_tools(root)
    try:
        import serial
    except ImportError:
        raise CannotMeasure("pyserial is missing: pip install pyserial") from None
    hw.ROOT = str(REPO)  # build into out/ of this repository
    try:
        with hw.lock_board():
            bitstream, build = hw.build(board_case(root, circuit), False, root=str(root))
            name = hw.find_port()  # attaches the board to WSL2 if need be
            hw.load(bitstream)  # SRAM only
            with serial.Serial(name, BAUD, exclusive=True) as port:
                link = SerialLink(port)
                _ping(link, build)
                yield link, build
    except (hw.CannotMeasure, serial.SerialException) as e:
        raise CannotMeasure(str(e)) from e
