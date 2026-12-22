// One two-pin part: a voltage source, a resistor, a capacitor or an inductor. The same
// arithmetic as _tick and _next_state in wavesim/fixed_sim.py.
//
// a_*: the waves arriving from the nets. b_*: the waves the part sends to them.
// Nothing is cut here: b is two bits wider than a wave, like the integer model.
//
// J sets the links of the part. 0: half of its port resistance. j > 0, for a capacitor
// with no pin on ground: (2**j - 0.5) times it.
`timescale 1ns / 1ps
`default_nettype none

module wave_part #(
    parameter W = 24,   // bits of a wave
    parameter SW = 26,  // bits of `source` and of a state, W to W + 2
    parameter J = 0
) (
    input  wire signed [W-1:0]  a_pos,
    input  wire signed [W-1:0]  a_neg,
    // V: the source. C: its state. L: minus its state. R: 0
    input  wire signed [SW-1:0] source,
    output wire signed [W+1:0]  b_pos,
    output wire signed [W+1:0]  b_neg,
    // what a C or an L carries to the next sample, once the waves have settled
    output wire signed [SW-1:0] next_state
);
    // the voltage the part sees on its pins: 2 x (a_pos - a_neg)
    wire signed [W+1:0] seen = (a_pos - a_neg) <<< 1;
    wire signed [W+2:0] diff = seen - source;

    // link resistance x current = diff x (2**(J+1) - 1) / 2**(J+2), rounded (ties go up):
    // a shift and a subtract, no multiplier. For J = 0 it is diff / 4.
    wire signed [W+J+4:0] scaled = (diff <<< (J + 1)) - diff;
    wire signed [W+J+4:0] biased = scaled + (1 <<< (J + 1));
    wire signed [W+J+4:0] drop = biased >>> (J + 2);

    assign b_pos = a_pos - drop;
    assign b_neg = a_neg + drop;

    generate
        if (J == 0) begin : plain
            assign next_state = seen;
        end else begin : floating
            // (2**J - 1) / 2**J of (seen - source) comes off
            wire signed [W+J+3:0] back = ((diff <<< J) - diff + (1 <<< (J - 1))) >>> J;
            assign next_state = seen - back;
        end
    endgenerate
endmodule

`default_nettype wire
