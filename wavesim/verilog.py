"""Writes the Verilog of one circuit: every part and every net side by side.

This is the "one synthesis per circuit" way of docs/10. The modules of a part and of a
net are in ``rtl/``; this writes the top module ``wave_circuit`` that wires them as the
netlist says. The net coefficients are the ones the integer model uses, so the Verilog
and :mod:`wavesim.fixed_sim` compute the same bits. One tick is one clock.

So far only voltage sources and resistors are written.
"""

from __future__ import annotations

import numpy as np

from .fixed_sim import FixedFormat, net_coefficients, pin_nodes
from .float_sim import WaveNetwork
from .links import part_links
from .netlist import GROUND, Netlist, Part, node_count

TOP_MODULE = "wave_circuit"
_SUPPORTED_KINDS = ("V", "R")


def verilog_of(net: Netlist, observe_node: int, ticks: int, fmt: FixedFormat | None = None) -> str:
    """The Verilog of ``net``. ``out`` is the voltage of ``observe_node`` after ``ticks``
    ticks, in LSB of ``fmt``; ``source`` drives the circuit's one voltage source."""
    fmt = fmt if fmt is not None else FixedFormat()
    _check(net, observe_node, ticks, fmt)
    network = WaveNetwork(net, link_ohm=part_links(net))
    coefs = net_coefficients(network, fmt.coef_bits)
    lines = [
        *_header(net, observe_node, ticks, fmt),
        *_parts(network),
        *_nets(network, coefs, fmt),
        *_control(network, observe_node, ticks),
        "endmodule",
        "",
        "`default_nettype wire",
        "",
    ]
    return "\n".join(lines)


def _check(net: Netlist, observe_node: int, ticks: int, fmt: FixedFormat) -> None:
    if not all(isinstance(e, Part) and e.kind in _SUPPORTED_KINDS for e in net):
        raise ValueError("so far only voltage sources and resistors are written")
    if sum(e.kind == "V" for e in net) != 1:
        raise ValueError("the Verilog has one source port: give exactly one voltage source")
    if not 1 <= observe_node <= node_count(net):
        raise ValueError(f"observe_node {observe_node} is not a node of the netlist")
    if ticks < 1:
        raise ValueError("ticks must be at least 1")
    if fmt.rounding != "nearest":
        raise ValueError(f"rounding {fmt.rounding!r} is not written; use 'nearest'")
    if fmt.net_form != "sum":
        raise ValueError(f"net_form {fmt.net_form!r} is not written; use 'sum'")


def _header(net: Netlist, observe_node: int, ticks: int, fmt: FixedFormat) -> list[str]:
    w = fmt.word_bits
    return [
        "// Written by wavesim/verilog.py. Do not edit.",
        f"// {len(net)} parts, {node_count(net)} nets, {ticks} ticks a sample,",
        f"// output: node {observe_node}, 1 V = {1 << fmt.frac_bits}",
        "`timescale 1ns / 1ps",
        "`default_nettype none",
        "",
        f"module {TOP_MODULE} (",
        "    input  wire                    clk,",
        "    input  wire                    rst,     // clears the waves",
        "    input  wire                    start,   // take `source`, run one sample",
        f"    input  wire signed [{w - 1}:0]      source,",
        "    output reg                     done,    // one clock: `out` is new",
        f"    output reg  signed [{w + 2}:0]      out",
        ");",
        f"    localparam W = {w};",
        "    reg signed [W-1:0] source_held;",
        f"    reg [{ticks.bit_length() - 1}:0] ticks_left;",
    ]


def _parts(network: WaveNetwork) -> list[str]:
    """Pin ``2k`` is the pos pin of part ``k`` and pin ``2k + 1`` its neg pin."""
    lines = []
    for k, part in enumerate(network.parts):
        pos, neg = 2 * k, 2 * k + 1
        source = "source_held" if part.kind == "V" else "{W{1'b0}}"
        lines += [
            "",
            f"    // part {k}: {part.kind} {part.value:g} ohm, node {part.pos} to {part.neg}",
            f"    reg  signed [W-1:0] a{pos}, a{neg};",
            f"    wire signed [W+1:0] b{pos}, b{neg};",
            f"    wave_part #(.W(W)) part{k} (",
            f"        .a_pos(a{pos}), .a_neg(a{neg}), .source({source}),",
            f"        .b_pos(b{pos}), .b_neg(b{neg})",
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
    pins = range(2 * network.part_count)
    count = f"{ticks.bit_length()}'d{ticks}"
    return [
        "",
        "    always @(posedge clk) begin",
        "        done <= 1'b0;",
        "        if (rst) begin",
        "            ticks_left <= 0;",
        "            out <= 0;",
        *(f"            a{pin} <= 0;" for pin in pins),
        "        end else if (ticks_left != 0) begin",
        *(f"            a{pin} <= next{pin};" for pin in pins),
        "            ticks_left <= ticks_left - 1'b1;",
        "            if (ticks_left == 1) begin",
        f"                out <= v{observe_node};",
        "                done <= 1'b1;",
        "            end",
        "        end else if (start) begin",
        "            source_held <= source;",
        f"            ticks_left <= {count};",
        "        end",
        "    end",
    ]
