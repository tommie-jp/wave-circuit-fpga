"""Writes the Verilog of one circuit: every part and every net side by side.

This is the "one synthesis per circuit" way of docs/10. The modules of a part and of a
net are in ``rtl/``; this writes the top module ``wave_circuit`` that wires them as the
netlist says. The net coefficients, the links and the diode's table are the ones the
integer model uses, so the Verilog and :mod:`wavesim.fixed_sim` compute the same bits.
One tick is one clock, or two in a circuit with a diode (its table is read on the clock);
after the ticks of a sample one more clock stores the states of the C and L.

So far voltage sources, resistors, capacitors, inductors and diodes are written.
"""

from __future__ import annotations

import operator
from dataclasses import dataclass

import numpy as np

from .diode import DiodeModel
from .fixed_sim import FixedFormat, diode_table, net_coefficients, pin_nodes
from .float_sim import WaveNetwork
from .links import part_links
from .netlist import DEFAULT_SAMPLE_RATE_HZ, GROUND, Netlist, Part, node_count

TOP_MODULE = "wave_circuit"
TABLE_MODULE = "wave_diode_table"
_SUPPORTED_KINDS = ("V", "R", "C", "L", "D")
_STATEFUL_KINDS = ("C", "L")


def clocks_per_tick(net: Netlist) -> int:
    """With a diode a tick is two clocks: its tables read the waves, then the waves move."""
    return 2 if any(isinstance(e, Part) and e.kind == "D" for e in net) else 1


@dataclass(frozen=True)
class _DiodeRom:
    """The table of a diode as words of a ROM: {entry, rise to the next entry}."""

    words: tuple[int, ...]
    low_bits: int  # signed
    delta_bits: int  # unsigned
    step_bits: int  # an entry every 2**step_bits LSB of the seen voltage

    @property
    def width(self) -> int:
        return self.low_bits + self.delta_bits

    @property
    def address_bits(self) -> int:
        return (len(self.words) - 1).bit_length()


def _diode_rom(model: DiodeModel, fmt: FixedFormat) -> _DiodeRom:
    table = diode_table(model, fmt)
    low, delta = table[:-1], np.diff(table)
    if (delta < 0).any():
        raise ValueError("the diode's table must not fall")
    delta_bits = max(int(delta.max()).bit_length(), 1)
    low_bits = int(max(low.max(), -low.min() - 1, 0)).bit_length() + 1
    mask = (1 << low_bits) - 1
    words = tuple(((int(v) & mask) << delta_bits) | int(d) for v, d in zip(low, delta, strict=True))
    return _DiodeRom(words, low_bits, delta_bits, fmt.diode_step_bits)


def verilog_of(
    net: Netlist,
    observe_node: int,
    ticks: int,
    fmt: FixedFormat | None = None,
    sample_rate_hz: float = DEFAULT_SAMPLE_RATE_HZ,
    diode: DiodeModel | None = None,
) -> str:
    """The Verilog of ``net``. ``out`` is the voltage of ``observe_node`` after ``ticks``
    ticks, in LSB of ``fmt``; ``source`` drives the circuit's one voltage source.
    ``diode`` gives the constants of every diode (the default is the integer model's)."""
    fmt = fmt if fmt is not None else FixedFormat()
    ticks = operator.index(ticks)  # a numpy integer too, but not 2.5
    _check(net, observe_node, ticks, fmt, sample_rate_hz)
    links = part_links(net, sample_rate_hz, fmt.capacitor_link_scale)
    network = WaveNetwork(net, sample_rate_hz=sample_rate_hz, link_ohm=links)
    coefs = net_coefficients(network, fmt.coef_bits)
    if (coefs < 0).any():
        raise ValueError(f"coef_bits={fmt.coef_bits} is too few: a net weight came out negative")
    rom = None
    if clocks_per_tick(net) == 2:
        rom = _diode_rom(diode if diode is not None else DiodeModel(), fmt)
    lines = [
        *_header(net, observe_node, ticks, fmt, sample_rate_hz, rom),
        *_parts(network, fmt, rom),
        *_nets(network, coefs, fmt),
        *_control(network, observe_node, ticks),
        "endmodule",
        "",
        "`default_nettype wire",
        "",
    ]
    return "\n".join(lines)


def _check(
    net: Netlist, observe_node: int, ticks: int, fmt: FixedFormat, sample_rate_hz: float
) -> None:
    if not all(isinstance(e, Part) and e.kind in _SUPPORTED_KINDS for e in net):
        raise ValueError("so far only voltage sources, resistors, capacitors, inductors and diodes")
    if clocks_per_tick(net) == 2 and fmt.diode_seen_bits != fmt.word_bits + 2:
        raise ValueError("diode_seen_bits must be word_bits + 2: the table index is cut from it")
    if sum(isinstance(e, Part) and e.kind == "V" for e in net) != 1:
        raise ValueError("the Verilog has one source port: give exactly one voltage source")
    if not 1 <= observe_node <= node_count(net):
        raise ValueError(f"observe_node {observe_node} is not a node of the netlist")
    if ticks < 1:
        raise ValueError("ticks must be at least 1")
    if not sample_rate_hz > 0.0:
        raise ValueError("sample_rate_hz must be positive")
    if fmt.rounding != "nearest":
        raise ValueError(f"rounding {fmt.rounding!r} is not written; use 'nearest'")
    if fmt.net_form != "sum":
        raise ValueError(f"net_form {fmt.net_form!r} is not written; use 'sum'")


def _header(
    net: Netlist,
    observe_node: int,
    ticks: int,
    fmt: FixedFormat,
    sample_rate_hz: float,
    rom: _DiodeRom | None,
) -> list[str]:
    w = fmt.word_bits
    return [
        "// Written by wavesim/verilog.py. Do not edit.",
        f"// {len(net)} parts, {node_count(net)} nets, {ticks} ticks a sample,",
        f"// {sample_rate_hz:g} samples a second, output: node {observe_node},",
        f"// 1 V = {1 << fmt.frac_bits}",
        "`timescale 1ns / 1ps",
        "`default_nettype none",
        "",
        *(_table_module(rom) if rom else []),
        f"module {TOP_MODULE} (",
        "    input  wire                    clk,",
        "    input  wire                    rst,     // clears the waves and the states",
        "    input  wire                    start,   // take `source`, run one sample",
        f"    input  wire signed [{w - 1}:0]      source,",
        "    output reg                     done,    // one clock: `out` is new",
        f"    output reg  signed [{w + 2}:0]      out",
        ");",
        f"    localparam W = {w};",
        f"    localparam SW = {w + fmt.state_extra_bits};  // a state",
        "    reg signed [W-1:0] source_held;",
        f"    reg [{ticks.bit_length() - 1}:0] ticks_left;",
        "    reg store;  // the ticks are over: store the states",
    ]


def _table_module(rom: _DiodeRom) -> list[str]:
    digits = (rom.width + 3) // 4
    return [
        "// the table of a diode: {answer, rise to the next} for every step of the seen voltage",
        f"module {TABLE_MODULE} (",
        "    input  wire        clk,",
        f"    input  wire [{rom.address_bits - 1}:0] address,",
        f"    output reg  [{rom.width - 1}:0] entry",
        ");",
        f"    reg [{rom.width - 1}:0] mem [0:{len(rom.words) - 1}];",
        "    initial begin",
        *(f"        mem[{i}] = {rom.width}'h{w:0{digits}x};" for i, w in enumerate(rom.words)),
        "    end",
        "    always @(posedge clk) entry <= mem[address];",
        "endmodule",
        "",
    ]


def _diode(part: Part, k: int, rom: _DiodeRom) -> list[str]:
    pos, neg = 2 * k, 2 * k + 1
    widths = (
        f".STEP_BITS({rom.step_bits}), .LOW_BITS({rom.low_bits}), .DELTA_BITS({rom.delta_bits})"
    )
    return [
        "",
        f"    // part {k}: D, node {part.pos} to {part.neg}",
        f"    reg  signed [W-1:0] a{pos}, a{neg};",
        f"    wire signed [W+1:0] b{pos}, b{neg};",
        f"    wire [{rom.address_bits - 1}:0] address{k};",
        f"    wire [{rom.width - 1}:0] entry{k};",
        f"    {TABLE_MODULE} table{k} (.clk(clk), .address(address{k}), .entry(entry{k}));",
        f"    wave_diode #(.W(W), {widths}) part{k} (",
        f"        .a_pos(a{pos}), .a_neg(a{neg}), .address(address{k}), .entry(entry{k}),",
        f"        .b_pos(b{pos}), .b_neg(b{neg})",
        "    );",
    ]


def _parts(network: WaveNetwork, fmt: FixedFormat, rom: _DiodeRom | None) -> list[str]:
    """Pin ``2k`` is the pos pin of part ``k`` and pin ``2k + 1`` its neg pin."""
    lines = []
    for k, part in enumerate(network.parts):
        pos, neg = 2 * k, 2 * k + 1
        if part.kind == "D":
            assert rom is not None
            lines += _diode(part, k, rom)
            continue
        floating = part.kind == "C" and GROUND not in (part.pos, part.neg)
        shift = fmt.capacitor_link_shift if floating else 0
        unit = {"V": "ohm", "R": "ohm", "C": "F", "L": "H"}[part.kind]
        lines += [
            "",
            f"    // part {k}: {part.kind} {part.value:g} {unit}, node {part.pos} to {part.neg}",
            f"    reg  signed [W-1:0] a{pos}, a{neg};",
            f"    wire signed [W+1:0] b{pos}, b{neg};",
        ]
        if part.kind in _STATEFUL_KINDS:
            sign = "-" if part.kind == "L" else ""
            lines += [
                f"    reg  signed [SW-1:0] state{k};",
                f"    wire signed [SW-1:0] next_state{k};",
                f"    wire signed [SW-1:0] source{k} = {sign}state{k};",
            ]
            stored = f"next_state{k}"
        else:
            value = "source_held" if part.kind == "V" else "0"
            lines.append(f"    wire signed [SW-1:0] source{k} = {value};")
            stored = ""
        lines += [
            f"    wave_part #(.W(W), .SW(SW), .J({shift})) part{k} (",
            f"        .a_pos(a{pos}), .a_neg(a{neg}), .source(source{k}),",
            f"        .b_pos(b{pos}), .b_neg(b{neg}), .next_state({stored})",
            "    );",
        ]
    return lines


def _nets(network: WaveNetwork, coefs: np.ndarray, fmt: FixedFormat) -> list[str]:
    nodes = pin_nodes(network)
    lines = []
    next_wave = {int(pin): f"-b{pin}" for pin in np.flatnonzero(nodes == GROUND)}
    for node in range(1, node_count(network.net) + 1):
        pins = [int(pin) for pin in np.flatnonzero(nodes == node)]
        # a Verilog concatenation starts with the highest bits, so pin 0 goes last
        weights = ", ".join(f"{fmt.coef_bits + 1}'d{coefs[pin]}" for pin in reversed(pins))
        waves = ", ".join(f"b{pin}" for pin in reversed(pins))
        lines += [
            "",
            f"    wire signed [W+2:0] v{node};",
            f"    wire [{len(pins)}*W-1:0] back{node};",
            f"    wave_net #(.PINS({len(pins)}), .W(W), .COEF_BITS({fmt.coef_bits}),",
            f"               .COEFS({{{weights}}})) net{node} (",
            f"        .from_parts({{{waves}}}), .to_parts(back{node}), .voltage(v{node})",
            "    );",
        ]
        next_wave |= {pin: f"back{node}[{i}*W +: W]" for i, pin in enumerate(pins)}
    lines += ["", "    // the waves of the next tick; a pin on ground gets its own back, inverted"]
    lines += [f"    wire signed [W-1:0] next{pin} = {next_wave[pin]};" for pin in sorted(next_wave)]
    return lines


def _control(network: WaveNetwork, observe_node: int, ticks: int) -> list[str]:
    """``ticks`` ticks move the waves, then one clock stores the states."""
    pins = range(2 * network.part_count)
    states = [k for k, part in enumerate(network.parts) if part.kind in _STATEFUL_KINDS]
    count = f"{ticks.bit_length()}'d{ticks}"
    tables = clocks_per_tick(network.net) == 2
    declare = ["", "    reg settled;  // the tables have read the waves of this tick"]
    clear = ["            settled <= 1'b0;"]
    wait = [
        "        end else if (ticks_left != 0 && !settled) begin",
        "            settled <= 1'b1;    // the tables read the new waves",
    ]
    return [
        *(declare if tables else []),
        "",
        "    always @(posedge clk) begin",
        "        done <= 1'b0;",
        "        if (rst) begin",
        "            ticks_left <= 0;",
        "            store <= 1'b0;",
        "            out <= 0;",
        *(clear if tables else []),
        *(f"            a{pin} <= 0;" for pin in pins),
        *(f"            state{k} <= 0;" for k in states),
        *(wait if tables else []),
        "        end else if (ticks_left != 0) begin",
        *(clear if tables else []),
        *(f"            a{pin} <= next{pin};" for pin in pins),
        "            ticks_left <= ticks_left - 1'b1;",
        "            if (ticks_left == 1) begin",
        f"                out <= v{observe_node};",
        "                store <= 1'b1;",
        "            end",
        "        end else if (store) begin",
        *(f"            state{k} <= next_state{k};" for k in states),
        "            store <= 1'b0;",
        "            done <= 1'b1;",
        "        end else if (start) begin",
        "            source_held <= source;",
        f"            ticks_left <= {count};",
        "        end",
        "    end",
    ]
