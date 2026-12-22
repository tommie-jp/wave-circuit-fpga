// Testbench: feeds one source word per sample to the generated wave_circuit and
// writes what it answers. Both files hold one signed decimal number per line.
//
//   vvp -N sim +in=in.txt +out=out.txt
`timescale 1ns / 1ps
`default_nettype none

module wave_tb;
    parameter W = 24;
    localparam LIMIT = 100000;  // clocks to wait for one sample

    reg clk = 1'b0;
    reg rst = 1'b1;
    reg start = 1'b0;
    reg signed [W-1:0] source = 0;
    wire done;
    wire signed [W+2:0] out;

    wave_circuit dut (
        .clk(clk), .rst(rst), .start(start), .source(source), .done(done), .out(out)
    );

    always #5 clk = ~clk;

    reg [8*1024-1:0] in_path;
    reg [8*1024-1:0] out_path;
    integer fin, fout, value, waited;

    initial begin
        if (!$value$plusargs("in=%s", in_path) || !$value$plusargs("out=%s", out_path)) begin
            $display("need +in=FILE and +out=FILE");
            $fatal(1);
        end
        fin = $fopen(in_path, "r");
        fout = $fopen(out_path, "w");
        if (fin == 0 || fout == 0) begin
            $display("cannot open the files");
            $fatal(1);
        end
        repeat (2) @(negedge clk);
        rst = 1'b0;
        while ($fscanf(fin, "%d", value) == 1) begin
            @(negedge clk);
            source = value;
            start = 1'b1;
            @(negedge clk);
            start = 1'b0;
            waited = 0;
            while (!done) begin
                @(negedge clk);
                waited = waited + 1;
                if (waited > LIMIT) begin
                    $display("no answer for a sample");
                    $fatal(1);
                end
            end
            $fwrite(fout, "%0d\n", out);
        end
        $fclose(fin);
        $fclose(fout);
        $finish;
    end
endmodule

`default_nettype wire
