// The PC in a simulation (hwtest/serial_sim.py): sends the frames of +frames=<file> over
// `rxd`, and writes every byte that comes back on `txd` to +replies=<file> and every
// sample the speaker takes to +speaker=<file>.
//
// The frames file is in hexadecimal, one number a line: for each frame the length of the
// request, the length of the reply to wait for, then the bytes of the request.
`timescale 1ns / 1ps
`default_nettype none
`ifndef HW_BUILD
`define HW_BUILD 32'd0
`endif

module serial_tb;
    localparam integer DIV2 = 27;
    localparam real    CLK_NS = 1000.0 / 27.0;
    localparam real    BIT_NS = CLK_NS * DIV2 / 2.0;
    localparam integer IDLE_CLOCKS = 5_400;     // 0.2 ms
`ifndef AUDIO_CLOCKS
`define AUDIO_CLOCKS 576     // the real speaker: 27 MHz / 576 = 46 875 samples a second
`endif
    localparam integer AUDIO_CLOCKS = `AUDIO_CLOCKS;

    reg clk = 1'b0;
    always #(CLK_NS / 2.0) clk = !clk;

    reg rxd = 1'b1;
    wire txd, rst, start, done, audio_on, led;
    wire signed [23:0] source;
    wire signed [26:0] out;
    wire signed [15:0] audio;

    reg audio_tick = 1'b0;
    integer audio_count = 0;
    always @(posedge clk) begin
        audio_tick <= audio_count == AUDIO_CLOCKS - 1;
        audio_count <= audio_count == AUDIO_CLOCKS - 1 ? 0 : audio_count + 1;
    end

    wave_serial #(
        .DIV2(DIV2), .PREFILL(64), .IDLE_CLOCKS(IDLE_CLOCKS), .BUILD(`HW_BUILD)
    ) dut (
        .clk(clk), .rxd(rxd), .txd(txd),
        .rst(rst), .start(start), .source(source), .done(done), .out(out),
        .audio_tick(audio_tick), .audio(audio), .audio_on(audio_on), .led(led)
    );
    wave_circuit u_circuit (
        .clk(clk), .rst(rst), .start(start), .source(source), .done(done), .out(out)
    );

    integer frames, replies, speaker;
    integer length, expected, value, received = 0, i, waited;
    reg [8*512-1:0] path;

    // the speaker takes `audio` once a tick; look just after the queue has moved
    always @(posedge clk) if (audio_tick) begin
        @(negedge clk);
        if (audio_on && audio !== 16'sd0) $fwrite(speaker, "%0d\n", audio);
    end

    // the PC's receiver
    reg [7:0] got;
    integer b;
    always begin
        @(negedge txd);
        #(BIT_NS * 1.5);
        for (b = 0; b < 8; b = b + 1) begin
            got[b] = txd;
            #(BIT_NS);
        end
        $fwrite(replies, "%02x\n", got);
        received = received + 1;
    end

    task send(input [7:0] data);
        integer k;
        begin
            rxd = 1'b0;
            #(BIT_NS);
            for (k = 0; k < 8; k = k + 1) begin
                rxd = data[k];
                #(BIT_NS);
            end
            rxd = 1'b1;
            #(BIT_NS);
        end
    endtask

    initial begin
        if (!$value$plusargs("frames=%s", path)) $fatal(1, "no +frames");
        frames = $fopen(path, "r");
        if (!$value$plusargs("replies=%s", path)) $fatal(1, "no +replies");
        replies = $fopen(path, "w");
        if (!$value$plusargs("speaker=%s", path)) $fatal(1, "no +speaker");
        speaker = $fopen(path, "w");
        #(BIT_NS * 4);
        while ($fscanf(frames, "%h", length) == 1) begin
            if ($fscanf(frames, "%h", expected) != 1) $fatal(1, "cut off frames file");
            received = 0;
            for (i = 0; i < length; i = i + 1) begin
                if ($fscanf(frames, "%h", value) != 1) $fatal(1, "cut off frames file");
                send(value);
            end
            waited = 0;
            while (received < expected && waited < 100_000) begin
                #(BIT_NS);
                waited = waited + 1;
            end
            if (expected == 0) #(CLK_NS * IDLE_CLOCKS * 2);
            else #(BIT_NS * 4);
            $fwrite(replies, "--\n");
        end
        // let the speaker play what is queued
        waited = 0;
        #(CLK_NS * IDLE_CLOCKS * 2);
        while (audio_on && waited < 100_000) begin
            #(CLK_NS * AUDIO_CLOCKS);
            waited = waited + 1;
        end
        $fclose(replies);
        $fclose(speaker);
        $finish;
    end
endmodule

`default_nettype wire
