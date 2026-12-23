// Runs a wave_circuit on samples that come from the PC over the USB serial, and returns
// the outputs or plays them on the speaker. The format of the frames is in
// hwtest/frame.py.
//
// One side talks at a time: the BL616 on the board loses bytes when it sends and
// receives together. So a whole block of samples is stored first, then worked off.
// The circuit only moves when a sample starts, so the pauses between blocks do not
// change its outputs.
//
// The speaker takes its samples from a queue. A block that does not fit waits, and its
// reply waits with it, which keeps the PC at the speed of the speaker.
//
// A gain, set by a request of its own between two blocks, multiplies every sample on its
// way into the circuit. It is 1 after power-up and stays until the next such request.
//
// `led` blinks while samples leave (to the PC or to the speaker) and is dark otherwise.
`timescale 1ns / 1ps
`default_nettype none

module wave_serial #(
    parameter DIV2 = 27,                    // a bit is DIV2/2 clocks: 2 Mbaud
    parameter BLOCK_AW = 11,                // at most 2^BLOCK_AW samples a block
    parameter FIFO_AW = 13,                 // the speaker's queue holds 2^FIFO_AW samples
    parameter PREFILL = 4096,               // it starts with this many, or when the line rests
    parameter IDLE_CLOCKS = 1_350_000,      // 50 ms without a byte: the line rests
    parameter BLINK_SAMPLES = 23_438,       // `led` changes after this many (0.5 s of sound)
    parameter ALIVE_CLOCKS = 2_700_000,     // dark this long after the last sample (0.1 s)
    parameter [31:0] BUILD = 32'd0
) (
    input  wire               clk,
    input  wire               rxd,
    output wire               txd,
    // the circuit
    output reg                rst,
    output reg                start,
    output reg  signed [23:0] source,
    input  wire               done,
    input  wire signed [26:0] out,
    // the amplifier
    input  wire               audio_tick,   // one clock a sample of the speaker
    output reg  signed [15:0] audio,
    output wire               audio_on,
    output wire               led
);
    localparam [31:0] POLY = 32'hEDB88320;  // CRC-32, the one of zlib
    localparam [7:0]  PLAY = 8'd2, GAIN = 8'd3;
    localparam [15:0] GAIN_ONE = 16'd256;   // the gain has 8 bits below the point
    localparam [4:0]  HEADER_LAST = 5'd15;  // a reply's header has 16 bytes

    localparam [3:0] S_MAGIC0 = 0, S_MAGIC1 = 1, S_CMD = 2, S_OPTIONS = 3, S_COUNT0 = 4,
                     S_COUNT1 = 5, S_DATA = 6, S_FETCH = 7, S_LOAD = 8, S_RUN = 9,
                     S_PUSH = 10, S_HEADER = 11, S_OUTPUT = 12, S_CRC = 13, S_SCALE = 14;

    function [31:0] crc_next(input [31:0] crc, input [7:0] value);
        integer i;
        reg [31:0] c;
        begin
            c = crc ^ {24'd0, value};
            for (i = 0; i < 8; i = i + 1) c = (c >> 1) ^ (c[0] ? POLY : 32'd0);
            crc_next = c;
        end
    endfunction

    // ---- the line ----
    wire [7:0] rx_data;
    wire       rx_valid, tx_busy;
    reg  [7:0] tx_data;
    reg        tx_start = 1'b0;

    serial_rx #(.DIV2(DIV2)) u_rx (.clk(clk), .rxd(rxd), .data(rx_data), .valid(rx_valid));
    serial_tx #(.DIV2(DIV2)) u_tx (
        .clk(clk), .start(tx_start), .data(tx_data), .txd(txd), .busy(tx_busy)
    );
    wire tx_ready = !tx_busy && !tx_start;

    reg [$clog2(IDLE_CLOCKS + 1)-1:0] idle = 0;
    wire rested = idle == IDLE_CLOCKS;

    // ---- the block ----
    reg [3:0]  state = S_MAGIC0;
    reg [7:0]  cmd = 0, options = 0;
    reg [15:0] count = 0;
    reg [15:0] index = 0;                   // the sample being received or worked
    reg [1:0]  byte_index = 0;
    reg [15:0] low_bytes = 0;
    reg [31:0] crc_in = 32'hFFFFFFFF, crc_out = 32'hFFFFFFFF;
    reg [15:0] underruns = 0;
    reg [4:0]  header_index = 0;
    reg signed [31:0] result = 0;
    initial begin rst = 1'b1; start = 1'b0; source = 0; tx_data = 0; end

    reg [23:0] samples [0:(1 << BLOCK_AW) - 1];
    reg [23:0] sample_q = 0;
    wire       sample_we = state == S_DATA && rx_valid && byte_index == 2;
    always @(posedge clk) begin
        if (sample_we) samples[index[BLOCK_AW-1:0]] <= {rx_data, low_bytes};
        sample_q <= samples[index[BLOCK_AW-1:0]];
    end

    wire        playing_block = cmd == PLAY;
    wire        gain_block = cmd == GAIN;
    wire [15:0] words_back = playing_block || gain_block ? 16'd0 : count;

    // ---- the gain ----
    reg  [15:0]        gain = GAIN_ONE;
    reg  signed [40:0] product = 0;
    wire signed [40:0] amplified = (product + 41'sd128) >>> 8;  // to the nearest, halves up
    wire signed [23:0] amplified_limited = amplified > 41'sd8388607 ? 24'sh7FFFFF
                                         : amplified < -41'sd8388608 ? 24'sh800000
                                         : amplified[23:0];
    always @(posedge clk) product <= $signed(sample_q) * $signed({1'b0, gain});

    // ---- the speaker's queue ----
    reg [15:0] queue [0:(1 << FIFO_AW) - 1];
    reg [15:0] queue_q = 0;
    reg [FIFO_AW-1:0] head = 0, tail = 0;
    reg [FIFO_AW:0]   level = 0;
    reg        ready = 1'b0;                // `queue_q` holds the oldest sample
    reg        playing = 1'b0, ran_dry = 1'b0;
    initial audio = 0;
    assign audio_on = playing;

    // the volume: a full-scale word (2^18) is the full scale of the speaker (2^15)
    wire signed [26:0] scaled = out >>> (5'd3 + {1'b0, options[7:4]});
    wire signed [15:0] limited = scaled > 27'sd32767 ? 16'sh7FFF
                               : scaled < -27'sd32768 ? 16'sh8000 : scaled[15:0];

    wire push = state == S_PUSH && level != (1 << FIFO_AW);
    wire pop = playing && audio_tick && ready;
    wire clear = state == S_DATA && rx_valid && options[0] && byte_index == 2
                 && index == count - 1;     // start over, with the block complete

    always @(posedge clk) begin
        if (push) queue[tail] <= limited;
        queue_q <= queue[head];
    end

    always @(posedge clk) begin
        ready <= level != 0 && !pop;
        if (clear) begin
            head <= 0;
            tail <= 0;
            level <= 0;
            ready <= 1'b0;
            playing <= 1'b0;
            ran_dry <= 1'b0;
            underruns <= 0;
            audio <= 0;
        end else begin
            if (push) tail <= tail + 1'b1;
            if (pop) head <= head + 1'b1;
            level <= level + (push ? 1'b1 : 1'b0) - (pop ? 1'b1 : 1'b0);
            if (!playing) begin
                audio <= 0;
                if (level >= PREFILL || (level != 0 && rested && state == S_MAGIC0))
                    playing <= 1'b1;
            end else if (audio_tick) begin
                if (ready) begin
                    audio <= queue_q;
                end else begin
                    playing <= 1'b0;        // dry: the end of the sound, or a gap
                    ran_dry <= 1'b1;
                    audio <= 0;
                end
            end
            // a sound that goes on after the queue ran dry has a gap in it
            if (ran_dry && state == S_DATA && rx_valid) begin
                ran_dry <= 1'b0;
                underruns <= underruns + 1'b1;
            end
        end
    end

    // ---- the reply ----
    reg [7:0] header_byte;
    wire [31:0] crc_in_final = ~crc_in, crc_out_final = ~crc_out;
    always @* begin
        case (header_index)
            5'd0:  header_byte = 8'h5A;
            5'd1:  header_byte = 8'hA5;
            5'd2:  header_byte = cmd;
            5'd3:  header_byte = options;
            5'd4:  header_byte = words_back[7:0];
            5'd5:  header_byte = words_back[15:8];
            5'd6:  header_byte = BUILD[7:0];
            5'd7:  header_byte = BUILD[15:8];
            5'd8:  header_byte = BUILD[23:16];
            5'd9:  header_byte = BUILD[31:24];
            5'd10: header_byte = underruns[7:0];
            5'd11: header_byte = underruns[15:8];
            5'd12: header_byte = crc_in_final[7:0];
            5'd13: header_byte = crc_in_final[15:8];
            5'd14: header_byte = crc_in_final[23:16];
            default: header_byte = crc_in_final[31:24];
        endcase
    end

    wire [7:0] result_byte = result[8 * byte_index +: 8];

    // ---- the frame, from the first byte of a request to the last of its reply ----
    wire receiving = state <= S_DATA;

    always @(posedge clk) begin
        rst <= 1'b0;
        start <= 1'b0;
        tx_start <= 1'b0;
        if (rx_valid) idle <= 0;
        else if (!rested) idle <= idle + 1'b1;

        if (receiving && state != S_MAGIC0 && rested && !rx_valid) begin
            state <= S_MAGIC0;              // the rest of the frame is not coming
        end else begin
            case (state)
                S_MAGIC0: if (rx_valid && rx_data == 8'hA5) state <= S_MAGIC1;
                S_MAGIC1: if (rx_valid) state <= rx_data == 8'h5A ? S_CMD : S_MAGIC0;
                S_CMD: if (rx_valid) begin
                    cmd <= rx_data;
                    state <= S_OPTIONS;
                end
                S_OPTIONS: if (rx_valid) begin
                    options <= rx_data;
                    state <= S_COUNT0;
                end
                S_COUNT0: if (rx_valid) begin
                    count[7:0] <= rx_data;
                    state <= S_COUNT1;
                end
                S_COUNT1: if (rx_valid) begin
                    count[15:8] <= rx_data;
                    index <= 0;
                    byte_index <= 0;
                    header_index <= 0;
                    crc_in <= 32'hFFFFFFFF;
                    crc_out <= 32'hFFFFFFFF;
                    if ({rx_data, count[7:0]} > (1 << BLOCK_AW)) state <= S_MAGIC0;
                    else if ({rx_data, count[7:0]} == 0) state <= S_HEADER;
                    else state <= S_DATA;
                end
                S_DATA: if (rx_valid) begin
                    crc_in <= crc_next(crc_in, rx_data);
                    if (byte_index == 0) low_bytes[7:0] <= rx_data;
                    if (byte_index == 1) low_bytes[15:8] <= rx_data;
                    if (byte_index != 2) begin
                        byte_index <= byte_index + 1'b1;
                    end else begin
                        byte_index <= 0;
                        if (index != count - 1) begin
                            index <= index + 1'b1;
                        end else begin
                            index <= 0;
                            rst <= options[0];
                            if (gain_block) gain <= low_bytes;
                            state <= playing_block ? S_FETCH : S_HEADER;
                        end
                    end
                end
                S_FETCH: state <= S_SCALE;  // `sample_q` follows `index`
                S_SCALE: state <= S_LOAD;   // `product` follows `sample_q`
                S_LOAD: begin
                    source <= amplified_limited;
                    start <= 1'b1;
                    state <= S_RUN;
                end
                S_RUN: if (done) begin
                    result <= out;
                    byte_index <= 0;
                    state <= playing_block ? S_PUSH : S_OUTPUT;
                end
                S_PUSH: if (push) begin
                    if (index == count - 1) begin
                        state <= S_HEADER;
                    end else begin
                        index <= index + 1'b1;
                        state <= S_FETCH;
                    end
                end
                S_HEADER: if (tx_ready) begin
                    tx_data <= header_byte;
                    tx_start <= 1'b1;
                    header_index <= header_index + 1'b1;
                    if (header_index == HEADER_LAST) begin
                        byte_index <= 0;
                        index <= 0;
                        state <= words_back == 0 ? S_CRC : S_FETCH;
                    end
                end
                S_OUTPUT: if (tx_ready) begin
                    tx_data <= result_byte;
                    tx_start <= 1'b1;
                    crc_out <= crc_next(crc_out, result_byte);
                    byte_index <= byte_index + 1'b1;
                    if (byte_index == 3) begin
                        if (index == count - 1) begin
                            state <= S_CRC;
                        end else begin
                            index <= index + 1'b1;
                            state <= S_FETCH;
                        end
                    end
                end
                S_CRC: if (tx_ready) begin
                    tx_data <= crc_out_final[8 * byte_index +: 8];
                    tx_start <= 1'b1;
                    byte_index <= byte_index + 1'b1;
                    if (byte_index == 3) state <= S_MAGIC0;
                end
                default: state <= S_MAGIC0;
            endcase
        end
    end

    // ---- the LED ----
    wire moved = pop || (state == S_OUTPUT && tx_ready && byte_index == 3);
    reg [$clog2(ALIVE_CLOCKS + 1)-1:0] alive_left = 0;
    reg [$clog2(BLINK_SAMPLES)-1:0] blink_count = 0;
    reg blink = 1'b1;
    wire alive = alive_left != 0;
    assign led = alive && blink;

    always @(posedge clk) begin
        if (moved) alive_left <= ALIVE_CLOCKS;
        else if (alive) alive_left <= alive_left - 1'b1;
        if (moved) begin
            if (blink_count == BLINK_SAMPLES - 1) begin
                blink_count <= 0;
                blink <= !blink;
            end else begin
                blink_count <= blink_count + 1'b1;
            end
        end
    end
endmodule

`default_nettype wire
