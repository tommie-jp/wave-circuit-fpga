// 8N1 UART whose bit is DIV2 half clocks long: 27 MHz and DIV2 = 27 make exactly
// 2 Mbaud. (A receiver that divides the clock by a whole number for 16 samples a bit
// cannot make this rate, nor 921600, from 27 MHz.)
`timescale 1ns / 1ps
`default_nettype none

module serial_rx #(
    parameter DIV2 = 27
) (
    input  wire       clk,
    input  wire       rxd,
    output reg  [7:0] data,
    output reg        valid     // one clock: `data` is a new byte
);
    reg [1:0]  sync = 2'b11;
    wire       line = sync[1];
    reg        busy = 1'b0;
    reg [15:0] count = 0;       // half clocks to the middle of the next bit
    reg [3:0]  bits = 0;        // 0 = start, 1 to 8 = data, 9 = stop
    reg [7:0]  shift = 0;
    initial begin data = 0; valid = 0; end

    always @(posedge clk) begin
        sync <= {sync[0], rxd};
        valid <= 1'b0;
        if (!busy) begin
            if (!line) begin
                busy <= 1'b1;
                count <= DIV2 / 2;  // half a bit
                bits <= 0;
            end
        end else if (count >= 2) begin
            count <= count - 16'd2;
        end else begin
            count <= count + DIV2 - 2;
            bits <= bits + 1'b1;
            if (bits == 0) begin
                if (line) busy <= 1'b0;     // a glitch, not a start bit
            end else if (bits <= 8) begin
                shift <= {line, shift[7:1]};
            end else begin
                busy <= 1'b0;
                if (line) begin             // a byte without its stop bit is dropped
                    data <= shift;
                    valid <= 1'b1;
                end
            end
        end
    end
endmodule

module serial_tx #(
    parameter DIV2 = 27
) (
    input  wire       clk,
    input  wire       start,    // send `data` (only while not busy)
    input  wire [7:0] data,
    output reg        txd,
    output wire       busy
);
    reg        active = 1'b0;
    reg [3:0]  left = 0;        // bits not yet put on the line
    reg [9:0]  shift = 10'h3FF;
    reg [15:0] count = 0;       // half clocks left of the bit on the line
    initial txd = 1'b1;         // a line stuck at 0 stops the UART of the BL616
    assign busy = active;

    always @(posedge clk) begin
        if (!active) begin
            if (start) begin
                active <= 1'b1;
                shift <= {1'b1, data, 1'b0};
                left <= 4'd10;
                count <= 0;
            end
        end else if (count >= 2) begin
            count <= count - 16'd2;
        end else if (left == 0) begin
            active <= 1'b0;             // the stop bit is over
        end else begin
            txd <= shift[0];
            shift <= {1'b1, shift[9:1]};
            left <= left - 1'b1;
            count <= count + DIV2 - 2;
        end
    end
endmodule

`default_nettype wire
