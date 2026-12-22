// Stands in for the board (like td4-debug-tb.v of tommie-circuit-workbook): one JTAG
// exchange for each line of standard input ({address, value}, 10 hex digits), answered on
// standard output in the words of the OpenOCD script of hw_jtag.py. The clock runs only
// while an exchange goes on.
`timescale 1ns / 1ps
`default_nettype none

module meter_tb;
    reg clk = 1'b0;
    always #18.5185 clk = ~clk;             // 27 MHz

    hw_top u (.clk(clk));

    reg [39:0] ask, got;
    integer    n;
    initial begin
        #2000 n = $fscanf(32'h8000_0000, "%h", ask);
        while (n == 1) begin
            u.u_bus.u_jtag.scan(1'b1, 40, ask, got);    // IR 0x43: send
            u.u_bus.u_jtag.scan(1'b0, 40, 40'd0, got);  // IR 0x42: receive
            $display("REG %h", got);
            $fflush;
            n = $fscanf(32'h8000_0000, "%h", ask);
        end
        $finish(0);
    end
endmodule

`default_nettype wire
