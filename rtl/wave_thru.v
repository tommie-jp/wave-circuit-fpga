// A wave_circuit that is a wire: the output is the input. It takes the place of a circuit
// to check the path from the PC and back (hwtest/audio.py).
`timescale 1ns / 1ps
`default_nettype none

module wave_circuit (
    input  wire               clk,
    input  wire               rst,
    input  wire               start,
    input  wire signed [23:0] source,
    output reg                done,
    output reg  signed [26:0] out
);
    initial begin done = 1'b0; out = 0; end

    always @(posedge clk) begin
        done <= start && !rst;
        if (rst) out <= 0;
        else if (start) out <= source;
    end
endmodule

`default_nettype wire
