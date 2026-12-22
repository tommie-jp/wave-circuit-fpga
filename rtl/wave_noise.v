// Pseudo-random source words for the meter: xorshift32, its top BITS bits, so within
// +-2^(BITS-1). The same words as Noise in hwtest/source.py.
//
// `word` is the next sample's; `advance` moves on to the one after it.
`timescale 1ns / 1ps
`default_nettype none

module wave_noise #(
    parameter W = 24,
    parameter BITS = 20,
    parameter [31:0] SEED = 32'h2545F491
) (
    input  wire                clk,
    input  wire                rst,
    input  wire                advance,
    output wire signed [W-1:0] word
);
    function [31:0] xorshift(input [31:0] x);
        reg [31:0] y;
        begin
            y = x ^ (x << 13);
            y = y ^ (y >> 17);
            xorshift = y ^ (y << 5);
        end
    endfunction

    reg [31:0] state = SEED;
    wire [31:0] next = xorshift(state);
    assign word = $signed(next[31:32-BITS]);  // sign-extended

    always @(posedge clk) begin
        if (rst) state <= SEED;
        else if (advance) state <= next;
    end
endmodule

`default_nettype wire
