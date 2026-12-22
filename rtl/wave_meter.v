// Measures a wave_circuit while it runs in real time (docs/12).
//
// It starts one sample every MOD/STEP clocks, feeds it a pseudo-random source word, and
// counts, sums and stores what comes out. It never says pass or fail: the PC reads the
// numbers over JTAG and compares them with the integer model (hwtest/meter.py).
//
// Registers (the addresses of hwtest/meter.py):
//   0 BUILD, 1 ID high, 2 ID low
//   3 CTRL       write bit 0: start over, bit 1: take a snapshot at the next sample
//   4 STATUS     bit 0 running, 1 late, 2 memory full, 3 CRC done, 4 snapshot pending,
//                    5 alive (the LED blinks while this is 1)
//   5 SAMPLES    6 CLOCKS    7 BUSY_MAX    8 LATE    12 OUT    (the snapshot)
//   9 CRC_END    samples the CRC covers (write before starting over)
//  10 CRC        CRC-32 of the outputs as little-endian 32-bit words
//  11 MEM_START  first sample kept (write before starting over)
//  16 MEM        write an index, read the sample kept there
//
// `led` blinks while samples keep ending: it changes every BLINK_SAMPLES samples, so a
// circuit that falls behind blinks slower and one that stops goes dark.
`timescale 1ns / 1ps
`default_nettype none

module wave_meter #(
    parameter W = 24,                       // a source word
    parameter OW = 27,                      // an output word, at most 32
    parameter STEP = 2,                     // a sample every MOD/STEP clocks:
    parameter MOD = 1125,                   //   27 MHz x 2 / 1125 = 48 kHz
    parameter DEPTH = 1024,                 // samples kept for reading back, a power of 2
    parameter SOURCE_BITS = 20,             // the source is within +-2^(SOURCE_BITS-1)
    parameter BLINK_SAMPLES = 24_000,       // `led` changes after this many (0.5 s)
    parameter ALIVE_CLOCKS = 2_700_000,     // dark this long after the last sample (0.1 s)
    parameter [31:0] SEED = 32'h2545F491,
    parameter [31:0] BUILD = 32'd0,
    parameter [63:0] ID = 64'd0
) (
    input  wire                 clk,
    // hw_jtag_bus: rdata answers addr combinationally, we is high for one clock
    input  wire        [6:0]    addr,
    input  wire                 we,
    input  wire        [31:0]   wdata,
    output reg         [31:0]   rdata,
    // the circuit
    output wire                 rst,
    output reg                  start,
    output reg  signed [W-1:0]  source,
    input  wire                 done,
    input  wire signed [OW-1:0] out,
    output wire                 led
);
    localparam AW = $clog2(DEPTH);
    localparam PW = $clog2(MOD + STEP);
    localparam [31:0] POLY = 32'hEDB88320;  // CRC-32, the one of zlib

    reg restart = 1'b1;                     // also clears the circuit at power-up
    assign rst = restart;

    reg [PW-1:0] phase = 0;
    wire [PW:0]  phase_sum = phase + STEP;
    wire         strobe = phase_sum >= MOD;

    reg [31:0] clocks = 0, lfsr = SEED, samples = 0, late = 0, busy_count = 0, busy_max = 0;
    reg [31:0] crc = 32'hFFFFFFFF, crc_end = 0, mem_start = 0;
    reg [5:0]  crc_bits = 0;
    reg        busy = 1'b0, mem_full = 1'b0, snap_pending = 1'b0;
    reg [31:0] snap_samples = 0, snap_clocks = 0, snap_busy = 0, snap_late = 0;
    reg signed [31:0] last_out = 0, snap_out = 0;
    initial begin start = 1'b0; source = 0; end

    function [31:0] xorshift(input [31:0] x);
        reg [31:0] y;
        begin
            y = x ^ (x << 13);
            y = y ^ (y >> 17);
            xorshift = y ^ (y << 5);
        end
    endfunction
    wire [31:0] lfsr_next = xorshift(lfsr);

    reg [$clog2(ALIVE_CLOCKS + 1)-1:0] alive_left = 0;
    wire alive = alive_left != 0;
    reg [$clog2(BLINK_SAMPLES)-1:0] blink_count = 0;
    reg blink = 1'b1;
    assign led = alive && blink;

    wire signed [31:0] out_word = out;      // sign-extended
    wire crc_done = samples >= crc_end && crc_bits == 0;

    // the samples from mem_start on; `offset` wraps to a huge number before it
    wire [31:0] offset = samples - mem_start;
    wire        keep = done && !restart && offset < DEPTH;
    reg [OW-1:0] mem [0:DEPTH-1];
    reg [OW-1:0] mem_q;
    reg [AW-1:0] mem_index = 0;
    wire signed [31:0] mem_word = $signed(mem_q);

    always @(posedge clk) begin
        if (keep) mem[offset[AW-1:0]] <= out;
        mem_q <= mem[mem_index];
    end

    always @(posedge clk) begin
        start <= 1'b0;
        if (restart) begin
            restart <= 1'b0;
            phase <= 0;
            clocks <= 0;
            lfsr <= SEED;
            samples <= 0;
            late <= 0;
            busy <= 1'b0;
            busy_count <= 0;
            busy_max <= 0;
            crc <= 32'hFFFFFFFF;
            crc_bits <= 0;
            mem_full <= 1'b0;
            snap_pending <= 1'b0;
            last_out <= 0;
            alive_left <= 0;
            blink_count <= 0;
            blink <= 1'b1;
        end else begin
            clocks <= clocks + 1;
            phase <= strobe ? phase_sum - MOD : phase_sum;
            if (busy) busy_count <= busy_count + 1;
            if (done) alive_left <= ALIVE_CLOCKS;
            else if (alive) alive_left <= alive_left - 1'b1;

            if (done) begin
                busy <= 1'b0;
                samples <= samples + 1;
                if (blink_count == BLINK_SAMPLES - 1) begin
                    blink_count <= 0;
                    blink <= !blink;
                end else begin
                    blink_count <= blink_count + 1'b1;
                end
                last_out <= out_word;
                if (busy_count > busy_max) busy_max <= busy_count;
                if (samples < crc_end) begin
                    crc <= crc ^ out_word;
                    crc_bits <= 6'd32;
                end
                if (offset == DEPTH - 1) mem_full <= 1'b1;
            end
            // one bit a clock: a sample period is longer than 32 clocks
            if (crc_bits != 0) begin
                crc <= (crc >> 1) ^ (crc[0] ? POLY : 32'd0);
                crc_bits <= crc_bits - 1'b1;
            end

            if (strobe) begin
                if (snap_pending) begin
                    snap_pending <= 1'b0;
                    snap_samples <= samples;
                    snap_clocks <= clocks;
                    snap_busy <= busy_max;
                    snap_late <= late;
                    snap_out <= last_out;
                end
                if (busy && !done) begin
                    late <= late + 1;       // this sample is lost
                end else begin
                    start <= 1'b1;
                    source <= $signed(lfsr_next[31:32-SOURCE_BITS]);
                    lfsr <= lfsr_next;
                    busy <= 1'b1;
                    busy_count <= 0;        // counts from `start` to `done`
                end
            end
        end

        if (we) begin
            case (addr)
                7'd3: begin
                    if (wdata[0]) restart <= 1'b1;
                    if (wdata[1]) snap_pending <= 1'b1;
                end
                7'd9:  crc_end <= wdata;
                7'd11: mem_start <= wdata;
                7'd16: mem_index <= wdata[AW-1:0];
                default: ;
            endcase
        end
    end

    always @* begin
        case (addr)
            7'd0:  rdata = BUILD;
            7'd1:  rdata = ID[63:32];
            7'd2:  rdata = ID[31:0];
            7'd4:  rdata = {26'd0, alive, snap_pending, crc_done, mem_full, late != 0, !restart};
            7'd5:  rdata = snap_samples;
            7'd6:  rdata = snap_clocks;
            7'd7:  rdata = snap_busy;
            7'd8:  rdata = snap_late;
            7'd9:  rdata = crc_end;
            7'd10: rdata = ~crc;
            7'd11: rdata = mem_start;
            7'd12: rdata = snap_out;
            7'd16: rdata = mem_word;
            default: rdata = 32'd0;
        endcase
    end
endmodule

`default_nettype wire
