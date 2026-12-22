"""What goes onto the board for one measurement: a circuit, its ticks and its sample strobe.

The top module wires three things: the JTAG bus of tommie-circuit-workbook, the meter
(rtl/wave_meter.v) and the circuit written by :mod:`wavesim.verilog`.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace

from experiments.rtl_resources import CIRCUITS as _CIRCUITS
from wavesim.fixed_sim import FixedFormat
from wavesim.netlist import DEFAULT_SAMPLE_RATE_HZ, Netlist
from wavesim.verilog import verilog_of

CLOCK_HZ = 27_000_000  # the crystal of the board
SAMPLE_RATE_HZ = int(DEFAULT_SAMPLE_RATE_HZ)
DEFAULT_TICKS = 32
MEMORY_DEPTH = 1024  # samples the meter keeps for reading back
CRC_CLOCKS = 32  # the meter folds a sample into the CRC one bit a clock
FMT = FixedFormat()

CIRCUITS = {name.lower().replace(" ", "-"): circuit for name, circuit in _CIRCUITS.items()}
_CASE_IDS = {  # at most 8 characters: they go into two registers
    "series-r": "wm-ser-r",
    "shunt-r": "wm-sht-r",
    "series-c": "wm-ser-c",
    "series-l": "wm-ser-l",
    "bridge": "wm-brdg",
    "lc-low-pass": "wm-lc-lp",
    "twin-t": "wm-twint",
}
BROKEN = ("coef", "ticks", "rate")  # designs that must fail (docs/12)


@dataclass(frozen=True)
class Design:
    name: str
    net: Netlist
    node: int
    ticks: int
    step: int  # a sample every mod/step clocks
    mod: int
    depth: int

    def __post_init__(self) -> None:
        # a sample ends ticks + 3 clocks after its strobe, before the next one; and the
        # CRC takes CRC_CLOCKS clocks a sample
        if self.mod // self.step < max(self.ticks + 4, CRC_CLOCKS + 1):
            raise ValueError(
                f"{self.ticks} ticks do not fit a sample period of {self.mod / self.step:g} clocks"
            )

    @property
    def case_id(self) -> str:
        return _CASE_IDS[self.name]

    @property
    def id_value(self) -> int:
        return int.from_bytes(self.case_id.encode().rjust(8, b"\0"), "big")

    def for_simulation(self) -> Design:
        """A sample every 48 clocks and a small memory: seconds of simulation, not hours."""
        return replace(self, step=1, mod=48, depth=64)


def design_of(name: str, ticks: int = DEFAULT_TICKS) -> Design:
    """The design as it runs on the board, at 48 kHz from the 27 MHz crystal."""
    net, node = CIRCUITS[name]
    common = math.gcd(CLOCK_HZ, SAMPLE_RATE_HZ)
    step, mod = SAMPLE_RATE_HZ // common, CLOCK_HZ // common
    return Design(name, net, node, ticks, step, mod, MEMORY_DEPTH)


def circuit_verilog(design: Design, broken: str | None = None) -> str:
    """The circuit. ``coef`` changes one net weight by one LSB; ``ticks`` gives it more
    ticks than a sample period holds."""
    ticks = design.mod // design.step + 38 if broken == "ticks" else design.ticks
    text = verilog_of(design.net, design.node, ticks, fmt=FMT)
    if broken != "coef":
        return text
    bits = FMT.coef_bits + 1
    changed, count = re.subn(
        rf"\.COEFS\(\{{{bits}'d(\d+)",
        lambda m: f".COEFS({{{bits}'d{int(m[1]) - 1}",
        text,
        count=1,
    )
    if count != 1:
        raise ValueError("no net weight to change")
    return changed


def top_verilog(design: Design, broken: str | None = None) -> str:
    """The top module ``hw_top``. ``rate`` makes every sample period one clock longer."""
    mod = design.mod + design.step if broken == "rate" else design.mod
    w = FMT.word_bits
    return f"""// Written by hwtest/design.py. Do not edit.
`timescale 1ns / 1ps
`default_nettype none
`ifndef HW_BUILD
`define HW_BUILD 32'd0
`endif

module hw_top (
    input  wire clk,
    output wire led_n     // LED0, blinking while the circuit runs
);
    wire [6:0] addr;
    wire we, rst, start, done, led;
    wire [31:0] wdata, rdata;
    wire signed [{w - 1}:0] source;
    wire signed [{w + 2}:0] out;

    hw_jtag_bus u_bus (.clk(clk), .addr(addr), .we(we), .wdata(wdata), .rdata(rdata));

    wave_meter #(
        .W({w}), .OW({w + 3}), .STEP({design.step}), .MOD({mod}), .DEPTH({design.depth}),
        .BUILD(`HW_BUILD), .ID(64'h{design.id_value:016x})
    ) u_meter (
        .clk(clk), .addr(addr), .we(we), .wdata(wdata), .rdata(rdata),
        .rst(rst), .start(start), .source(source), .done(done), .out(out), .led(led)
    );
    assign led_n = !led;

    wave_circuit u_circuit (
        .clk(clk), .rst(rst), .start(start), .source(source), .done(done), .out(out)
    );
endmodule

`default_nettype wire
"""
