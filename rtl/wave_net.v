// One net (connection point). Its voltage is the weighted mean of twice the waves its
// pins send, and each pin gets back the voltage minus what it sent.
// The same arithmetic as _node_voltages in wavesim/fixed_sim.py ("sum" form).
//
// COEFS holds one unsigned weight per pin, pin 0 in the lowest bits. The weights of a
// net add up to 1 << COEF_BITS.
`timescale 1ns / 1ps
`default_nettype none

module wave_net #(
    parameter PINS = 2,
    parameter W = 24,
    parameter COEF_BITS = 17,
    parameter [PINS*(COEF_BITS+1)-1:0] COEFS = 0
) (
    input  wire [PINS*(W+2)-1:0] from_parts,  // b of each pin
    output wire [PINS*W-1:0]     to_parts,    // the next a of each pin
    output wire signed [W+2:0]   voltage      // can be wider than a wave
);
    localparam BW = W + 2;
    localparam SUMW = W + COEF_BITS + 6;

    reg signed [SUMW-1:0] sum;
    reg signed [BW:0] twice;
    integer k;

    always @* begin
        sum = 1 <<< (COEF_BITS - 1);  // round to the nearest
        for (k = 0; k < PINS; k = k + 1) begin
            twice = $signed(from_parts[k*BW +: BW]) <<< 1;
            sum = sum + twice * $signed({1'b0, COEFS[k*(COEF_BITS+1) +: COEF_BITS+1]});
        end
    end

    assign voltage = sum >>> COEF_BITS;

    genvar i;
    generate
        for (i = 0; i < PINS; i = i + 1) begin : back
            assign to_parts[i*W +: W] = voltage - $signed(from_parts[i*BW +: BW]);
        end
    endgenerate
endmodule

`default_nettype wire
