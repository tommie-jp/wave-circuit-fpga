// One two-pin part whose links are half of its port resistance: a voltage source
// or a resistor. The same arithmetic as _tick in wavesim/fixed_sim.py.
//
// a_*: the waves arriving from the nets. b_*: the waves the part sends to them.
// Nothing is cut here: b is two bits wider than a wave, like the integer model.
`timescale 1ns / 1ps
`default_nettype none

module wave_part #(
    parameter W = 24
) (
    input  wire signed [W-1:0] a_pos,
    input  wire signed [W-1:0] a_neg,
    input  wire signed [W-1:0] source,  // 0 for a resistor
    output wire signed [W+1:0] b_pos,
    output wire signed [W+1:0] b_neg
);
    // the voltage the part sees on its pins: 2 x (a_pos - a_neg)
    wire signed [W+1:0] seen = (a_pos - a_neg) <<< 1;
    wire signed [W+2:0] diff = seen - source;
    // link resistance x current = diff / 4, rounded to the nearest (ties go up)
    wire signed [W+2:0] biased = diff + 2;
    wire signed [W+2:0] drop = biased >>> 2;

    assign b_pos = a_pos - drop;
    assign b_neg = a_neg + drop;
endmodule

`default_nettype wire
