"""What goes onto the board for one measurement: a circuit, its ticks and its sample strobe.

The top module wires four things: the JTAG bus of tommie-circuit-workbook, the meter
(rtl/wave_meter.v), a source module (:mod:`hwtest.source`) and the circuit written by
:mod:`wavesim.verilog`.

A circuit that samples faster than the board can run it (the crystal radio, 20 MHz) is
strobed slowly: it steps at its own rate, so its outputs are the same, but not in real time.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace

from experiments.rtl_resources import CIRCUITS as _CIRCUITS
from experiments.rtl_resources import SAMPLE_RATES as _SAMPLE_RATES
from wavesim.diode import DiodeModel
from wavesim.fixed_sim import FixedFormat
from wavesim.netlist import DEFAULT_SAMPLE_RATE_HZ, Netlist
from wavesim.signals import STATION_HZ, STATION_TONE_HZ
from wavesim.verilog import clocks_per_tick, verilog_of

from .source import Am, Noise, Source

CLOCK_HZ = 27_000_000  # the crystal of the board
SAMPLE_RATE_HZ = int(DEFAULT_SAMPLE_RATE_HZ)
DEFAULT_TICKS = 32
MEMORY_DEPTH = 1024  # samples the meter keeps for reading back
CRC_CLOCKS = 32  # the meter folds a sample into the CRC one bit a clock
FMT = FixedFormat()
LINEAR_NOISE_BITS = 20  # +-0.5 V: a 1 V step keeps the waves in their word
DIODE_NOISE_BITS = 22  # +-2 V: enough for a diode to conduct
BOARD_SAMPLES = 48_000  # what the CRC covers: a second of sound
RADIO_SAMPLES = 20_000  # 1 ms of the signal
# a diode that is not the one of the integer model: its table is what `table` gets wrong
WRONG_DIODE = DiodeModel(saturation_current=1.01 * DiodeModel().saturation_current)


def _slug(name: str) -> str:
    return name.lower().replace(" ", "-")


CIRCUITS = {_slug(name): circuit for name, circuit in _CIRCUITS.items()}
SAMPLE_RATES = {_slug(name): rate for name, rate in _SAMPLE_RATES.items()}
_CASE_IDS = {  # at most 8 characters: they go into two registers
    "series-r": "wm-ser-r",
    "shunt-r": "wm-sht-r",
    "series-c": "wm-ser-c",
    "series-l": "wm-ser-l",
    "bridge": "wm-brdg",
    "lc-low-pass": "wm-lc-lp",
    "twin-t": "wm-twint",
    "detector": "wm-detec",
    "clipper": "wm-clip",
    "doubler": "wm-dblr",
    "crystal-radio": "wm-xtal",
}
BROKEN = ("coef", "ticks", "rate", "table")  # designs that must fail (docs/12)


@dataclass(frozen=True)
class Design:
    name: str
    net: Netlist
    node: int
    ticks: int
    step: int  # a sample every mod/step clocks
    mod: int
    depth: int
    source: Source = Noise(LINEAR_NOISE_BITS)
    sample_rate_hz: float = DEFAULT_SAMPLE_RATE_HZ  # of the circuit, not of the strobe
    board_samples: int = BOARD_SAMPLES

    def __post_init__(self) -> None:
        # a sample ends tick_clocks + 3 clocks after its strobe, before the next one; and
        # the CRC takes CRC_CLOCKS clocks a sample
        if self.mod // self.step < max(self.tick_clocks + 4, CRC_CLOCKS + 1):
            raise ValueError(
                f"{self.ticks} ticks do not fit a sample period of {self.mod / self.step:g} clocks"
            )

    @property
    def tick_clocks(self) -> int:
        """Clocks the ticks of a sample take."""
        return self.ticks * clocks_per_tick(self.net)

    @property
    def strobe_hz(self) -> float:
        return CLOCK_HZ * self.step / self.mod

    @property
    def broken_kinds(self) -> tuple[str, ...]:
        return tuple(b for b in BROKEN if b != "table" or clocks_per_tick(self.net) == 2)

    @property
    def rtl_files(self) -> tuple[str, ...]:
        """The files of rtl/ the top module needs."""
        diode = ("wave_diode.v",) if clocks_per_tick(self.net) == 2 else ()
        return ("wave_part.v", "wave_net.v", "wave_meter.v", self.source.rtl, *diode)

    @property
    def case_id(self) -> str:
        return _CASE_IDS[self.name]

    @property
    def id_value(self) -> int:
        return int.from_bytes(self.case_id.encode().rjust(8, b"\0"), "big")

    def for_simulation(self) -> Design:
        """A sample every 48 clocks, or what the ticks need, and a small memory: seconds of
        simulation, not hours."""
        return replace(self, step=1, mod=max(48, self.tick_clocks + 8), depth=64)


def design_of(name: str, ticks: int = DEFAULT_TICKS) -> Design:
    """The design as it runs on the board: at 48 kHz from the 27 MHz crystal, or slower
    than its own sample rate for the crystal radio."""
    net, node = CIRCUITS[name]
    rate = SAMPLE_RATES.get(name, DEFAULT_SAMPLE_RATE_HZ)
    bits = DIODE_NOISE_BITS if clocks_per_tick(net) == 2 else LINEAR_NOISE_BITS
    if rate == DEFAULT_SAMPLE_RATE_HZ:
        common = math.gcd(CLOCK_HZ, SAMPLE_RATE_HZ)
        step, mod = SAMPLE_RATE_HZ // common, CLOCK_HZ // common
        return Design(name, net, node, ticks, step, mod, MEMORY_DEPTH, Noise(bits))
    mod = max(ticks * clocks_per_tick(net) + 8, 64)
    source = Am(STATION_HZ, STATION_TONE_HZ, rate)
    return Design(name, net, node, ticks, 1, mod, MEMORY_DEPTH, source, rate, RADIO_SAMPLES)


def circuit_verilog(design: Design, broken: str | None = None) -> str:
    """The circuit. ``coef`` changes one net weight by one LSB; ``ticks`` gives it more
    ticks than a sample period holds; ``table`` gives its diodes a saturation current
    1 % high."""
    if broken == "table" and "table" not in design.broken_kinds:
        raise ValueError(f"{design.name} has no diode: there is no table to get wrong")
    ticks = design.mod // design.step + 38 if broken == "ticks" else design.ticks
    diode = WRONG_DIODE if broken == "table" else None
    rate = design.sample_rate_hz
    text = verilog_of(design.net, design.node, ticks, FMT, rate, diode)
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
    wire we, rst, start, done, led, advance;
    wire [31:0] wdata, rdata;
    wire signed [{w - 1}:0] source, source_next;
    wire signed [{w + 2}:0] out;

    hw_jtag_bus u_bus (.clk(clk), .addr(addr), .we(we), .wdata(wdata), .rdata(rdata));

{design.source.instance(w)}

    wave_meter #(
        .W({w}), .OW({w + 3}), .STEP({design.step}), .MOD({mod}), .DEPTH({design.depth}),
        .BLINK_SAMPLES({round(design.strobe_hz / 2)}),
        .BUILD(`HW_BUILD), .ID(64'h{design.id_value:016x})
    ) u_meter (
        .clk(clk), .addr(addr), .we(we), .wdata(wdata), .rdata(rdata),
        .rst(rst), .start(start), .source(source), .advance(advance), .source_next(source_next),
        .done(done), .out(out), .led(led)
    );
    assign led_n = !led;

    wave_circuit u_circuit (
        .clk(clk), .rst(rst), .start(start), .source(source), .done(done), .out(out)
    );
endmodule

{design.source.tables()}
`default_nettype wire
"""
