// One diode: the voltage it sees picks an entry of a table, and a straight line to the
// next entry finishes the answer. The same arithmetic as diode_answer in
// wavesim/fixed_sim.py.
//
// The table is a ROM read on the clock (it becomes block RAM) and is written by
// wavesim/verilog.py. So the answer for the waves of one clock is there on the next one:
// the circuit holds the waves still for a clock, then moves them.
//
// An entry is {low, delta}: what the diode sends at the start of a step of the seen
// voltage, and how much that rises over the step.
`timescale 1ns / 1ps
`default_nettype none

module wave_diode #(
    parameter W = 24,           // bits of a wave
    parameter STEP_BITS = 14,   // an entry every 2^STEP_BITS LSB of the seen voltage
    parameter LOW_BITS = 25,    // signed
    parameter DELTA_BITS = 13   // unsigned
) (
    input  wire signed [W-1:0]            a_pos,
    input  wire signed [W-1:0]            a_neg,
    output wire [W+1-STEP_BITS:0]         address,  // of the table
    input  wire [LOW_BITS+DELTA_BITS-1:0] entry,    // of the table, a clock later
    output wire signed [W+1:0]            b_pos,
    output wire signed [W+1:0]            b_neg
);
    // the voltage the diode sees on its pins: 2 x (a_pos - a_neg), W + 2 bits
    wire signed [W+1:0] seen = (a_pos - a_neg) <<< 1;
    // from the bottom of its range instead of from 0: the top bit flips
    wire [W+1:0] offset = {~seen[W+1], seen[W:0]};
    assign address = offset[W+1:STEP_BITS];
    wire [STEP_BITS-1:0] along = offset[STEP_BITS-1:0];  // how far into the step

    wire signed [LOW_BITS-1:0] low = entry[LOW_BITS+DELTA_BITS-1:DELTA_BITS];
    wire [DELTA_BITS-1:0] delta = entry[DELTA_BITS-1:0];

    // delta x along / 2^STEP_BITS, rounded (ties go up): one multiplier
    wire [DELTA_BITS+STEP_BITS-1:0] product = delta * along;
    wire [DELTA_BITS+STEP_BITS:0] biased = product + (1 << (STEP_BITS - 1));
    wire [DELTA_BITS:0] rise = biased[DELTA_BITS+STEP_BITS:STEP_BITS];

    wire signed [W+1:0] drop = low + $signed({1'b0, rise});
    assign b_pos = a_pos - drop;
    assign b_neg = a_neg + drop;
endmodule

`default_nettype wire
