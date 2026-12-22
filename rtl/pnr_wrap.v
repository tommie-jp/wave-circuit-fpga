// Only to place and route wave_circuit and read its size and speed
// (experiments/rtl_resources.py): its ports go through shift registers on 3 pins,
// so no bit of it is optimised away. Not for running on a board.
`timescale 1ns / 1ps
`default_nettype none

module pnr_wrap (
    input  wire clk,
    input  wire din,
    output wire dout
);
    reg [25:0] in_shift;   // rst, start, source
    reg [27:0] out_shift;  // done, out
    wire done;
    wire signed [26:0] out;

    always @(posedge clk) begin
        in_shift <= {in_shift[24:0], din};
        out_shift <= done ? {done, out} : {out_shift[26:0], 1'b0};
    end

    wave_circuit core (
        .clk(clk), .rst(in_shift[25]), .start(in_shift[24]), .source(in_shift[23:0]),
        .done(done), .out(out)
    );

    assign dout = out_shift[27];
endmodule

`default_nettype wire
