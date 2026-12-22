// A 1 V carrier, 50 % modulated by a sine tone: what the antenna of the crystal radio
// gets. Two phase accumulators, each with its own copy of a sine table (wave_sine_table,
// written by hwtest/source.py). The same integers as Am in hwtest/source.py, 1 V = 2^20.
//
// `word` is the next sample's; `advance` moves on to the one after it. It settles two
// clocks after `advance` or `rst`; samples are much further apart.
`timescale 1ns / 1ps
`default_nettype none

module wave_am #(
    parameter W = 24,
    parameter [31:0] CARRIER_STEP = 0,  // phase a sample, 2^32 = one turn
    parameter [31:0] TONE_STEP = 0
) (
    input  wire                clk,
    input  wire                rst,
    input  wire                advance,
    output reg  signed [W-1:0] word
);
    reg [31:0] carrier_phase = 0, tone_phase = 0;
    wire signed [17:0] carrier, tone;  // +-(2^17 - 1)
    wave_sine_table carrier_table (.clk(clk), .address(carrier_phase[31:22]), .value(carrier));
    wave_sine_table tone_table (.clk(clk), .address(tone_phase[31:22]), .value(tone));

    // 1 + tone / 2, with 1 = 2^16: it stays positive
    wire signed [17:0] envelope = 18'sd65536 + (tone >>> 2);
    wire signed [35:0] product = envelope * carrier;

    initial word = 0;
    always @(posedge clk) begin
        if (rst) begin
            carrier_phase <= 0;
            tone_phase <= 0;
        end else if (advance) begin
            carrier_phase <= carrier_phase + CARRIER_STEP;
            tone_phase <= tone_phase + TONE_STEP;
        end
        word <= product >>> 13;
    end
endmodule

`default_nettype wire
