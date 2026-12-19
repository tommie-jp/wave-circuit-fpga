# Checking real-time operation on the board over JTAG

English translation of [12-実機のリアルタイム動作をJTAGで確かめる方法.md](12-実機のリアルタイム動作をJTAGで確かめる方法.md). The Japanese note is the original.

Written: 2026-12-20

A design note on how to check, over JTAG, that the circuit engine on the FPGA (Tang Nano 20K) runs correctly in real time.
Manual checks and automated tests use the same JTAG port.

**This repository has no Verilog yet. Nothing in this note has been tried, on a board or in simulation.**
What is written here falls into three kinds, and each sentence shows which kind it is.

| Kind | What it is | How a sentence shows it |
| --- | --- | --- |
| Records in the textbook | Things that another public repository ([tommie-circuit-workbook](https://github.com/tommie-jp/tommie-circuit-workbook), "the textbook" below) says were checked on a Tang Nano 20K. They were not checked again in this repository | The file that says so is named |
| Checked in this repository | Numbers measured by running the reference model, and numbers that follow from arithmetic | It says "measured" or "arithmetic" |
| Estimates | Proposals of this note. Not tried yet | It says "proposal", "expected" or "estimate" |

## Goal

- Check that the circuit **runs in real time** on the FPGA. This matters most.
- Generate the input inside the FPGA. Start with a method that needs no circuit outside the board.
- Check the output either inside the FPGA while it runs, or with a script on the PC after the run.
- Use JTAG to talk to the PC. One USB-C cable is enough, and it is the same path as programming.
- Use JTAG **in automated tests too**, not only when a person types commands by hand.

## Conclusion

- **The JTAG port can be built on the textbook's `hw_jtag_bus` (expected).** It reads and writes 32-bit values at 7-bit addresses.
  There are records of it running on a Tang Nano 20K, in the TD4 debugger among others ("What this builds on" below).
- **The engine is not stopped. It keeps running at 48 kHz while JTAG reads the counts (proposal).** Three numbers decide whether it runs in real time:
  the ratio of the clock count to the sample count, the largest number of clocks from the sample strobe to the end of the computation, and the number of samples that finished late.
- **The answer is checked by matching the integer model ([wavesim/fixed_sim.py](../wavesim/fixed_sim.py)) bit for bit (proposal).**
  A long span is compared by a CRC of the output. A short span is captured in memory inside the FPGA, read out and compared.
- **Automated tests have three levels (proposal).** Tests in Python alone, tests that talk to a Verilog simulation through the same JTAG protocol, and tests on the board.
  All three go through the same judging function. Every time, a deliberately broken circuit must also fail. This is the shape of the textbook's hardware tests.
- **Stopping and advancing one tick at a time is only for finding the cause of a mismatch.** It does not check real-time operation.
- **"Not enough time" and "not enough ticks" are different things, and this method sees only the first.**
  An output whose waves have not settled for lack of ticks still matches the integer model run with the same number of ticks ("Two kinds of shortage" below).

## What this builds on (records in the textbook)

The textbook's `tests/fpga-hw/` holds a circuit that reads and writes registers over JTAG, and the tools on the PC side.
The table below is what the textbook says. It was not checked again in this repository.

| Item | What it is | Where it is written |
| --- | --- | --- |
| `hw_jtag_bus` | Addressed reads and writes, connected to the `GW_JTAG` primitive in the FPGA. IR 0x43 sends 40 bits of {8-bit address, 32-bit value} (the top address bit set means write), and IR 0x42 reads {address, value}. The address comes back with the value, so a stale value is not mistaken for a new one | [rtl/hw-jtag.v](https://github.com/tommie-jp/tommie-circuit-workbook/blob/main/tests/fpga-hw/rtl/hw-jtag.v) |
| Address convention | Address 0 is the build ID, 1 and 2 are the circuit ID (8 characters). Addresses from 3 hold the values of each circuit | `hw_jtag` in the same file, [rtl/td4-debug.v](https://github.com/tommie-jp/tommie-circuit-workbook/blob/main/tests/fpga-hw/rtl/td4-debug.v) |
| PC side | OpenOCD uses the JTAG of the board's programmer chip (BL616). One line on standard input makes one exchange (`Link.transact`) | [hw_jtag.py](https://github.com/tommie-jp/tommie-circuit-workbook/blob/main/tests/fpga-hw/hw_jtag.py) |
| Reading while running | The registers of the TD4 were read without stopping it while it ran at 5 Hz. The values are captured as one 32-bit word, so values from different moments do not mix | [Step 6 and "How it works" in 11-22](https://github.com/tommie-jp/tommie-circuit-workbook/blob/main/06-fpga/11-cpu/22-td4-jtag-debugger.md) |
| Measuring a circuit at its real speed over JTAG | A Morse circuit runs at its real speed (15 WPM). A JTAG write presses the button, and JTAG reads the tone lengths that the FPGA counted | ["The JTAG window" in README.md](https://github.com/tommie-jp/tommie-circuit-workbook/blob/main/tests/fpga-hw/README.md), `cases/08-31.py` |
| Automated hardware test | Synthesize → program the SRAM → check the circuit ID and the build ID → read the counts and let the PC decide pass or fail. The exit code is 0 (pass), 1 (fail) or 2 (cannot measure). `--broken` programs a deliberately broken circuit, which must fail | README.md, [run.py](https://github.com/tommie-jp/tommie-circuit-workbook/blob/main/tests/fpga-hw/run.py) |
| Automated test over JTAG alone | 8 random programs are loaded into the TD4 and advanced 40 instructions each. The registers after every instruction are compared with a Python model written separately | [cases/11-01.py](https://github.com/tommie-jp/tommie-circuit-workbook/blob/main/tests/fpga-hw/cases/11-01.py) |
| The same test without a board | There is a simulation model of `GW_JTAG` and a testbench that speaks the same one-line protocol. The same judging function as on the board runs against iverilog | `rtl/hw-jtag-model.v`, `rtl/td4-debug-tb.v`, [test_td4.py](https://github.com/tommie-jp/tommie-circuit-workbook/blob/main/tests/fpga-hw/test_td4.py) |

According to the textbook, the TD4 debugger and the JTAG window case passed on a Tang Nano 20K between 2026-12-16 and 2026-12-19, and failed with `--broken` (README.md).
The tools are the OSS CAD Suite (Yosys, nextpnr, gowin_pack, openFPGALoader, OpenOCD).

## Overall shape (proposal)

```mermaid
---
title: Fig. 12-1 The engine keeps running, and JTAG reads what the measuring circuit counted (proposal)
---
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart LR
    PC["PC<br>test script<br>(OpenOCD)"] <-->|USB-C| BL["BL616<br>(programmer chip on the board)"]
    BL <-->|JTAG| BUS
    subgraph F["FPGA"]
        BUS["hw_jtag_bus<br>addressed reads and writes"] <--> REG["Measuring circuit<br>count, CRC, capture"]
        STB["Sample strobe<br>(made by counting clocks)"] --> GEN["Input generator<br>(integer table)"]
        STB --> ENG["Circuit engine<br>(parts and nets)"]
        GEN --> ENG
        STB --> REG
        ENG -->|"output, end of computation"| REG
    end
```

- **The input generator** outputs a sequence fixed by integers alone, such as a step, a square wave or a sine read from a table.
  The integer model gets the same integer sequence. If a rounded `math.sin` in Python and the table in the FPGA differ by even 1 LSB, a bit-for-bit comparison is not possible.
- **The measuring circuit** does not touch the computation of the engine. It only watches the strobe, the "end of computation" and the output from the side.
- **The FPGA does not say pass or fail.** The FPGA counts, takes the CRC and captures. The PC compares with the expected values (the same division of work as in the textbook's hardware tests).
- Reading does not stop the clock of the engine. `hw_jtag_bus` only hands the address received on the JTAG clock side over to the clock side of the circuit (rtl/hw-jtag.v).

## What to read (proposed registers)

Addresses 0 to 2 follow the textbook's convention. Those from 3 are a proposal, and both names and addresses are provisional.

| Address | Name | Direction | Contents |
| --- | --- | --- | --- |
| 0 | BUILD | Read | Build ID. Confirms that the circuit running is the one that was programmed |
| 1, 2 | ID | Read | Circuit ID (which circuit and which input the test is for) |
| 3 | CTRL | Write | Restart (clear the state and the counts, then run), latch the counts, switch to the mode that stops and advances one tick at a time |
| 4 | STATUS | Read | Running, a sample has finished late (stays set once set), the capture memory is full |
| 5 | SAMPLES | Read | Number of samples since the restart |
| 6 | CLOCKS | Read | Number of clocks since the restart |
| 7 | BUSY_MAX | Read | Largest number of clocks from the strobe to the end of the computation |
| 8 | LATE | Read | Number of times the next strobe came before the computation ended |
| 9 | CRC_END | Write | Sample number at which the CRC is closed |
| 10 | CRC | Read | CRC of the output from sample 0 up to just before sample CRC_END. It does not move after it is closed |
| 11 | MEM_START | Write | Sample number at which the captured span starts |
| 12 | OUT | Read | The newest output |
| 16 | MEM | Write, then read | Captured samples. Writing an index returns that word |

- **The counts are latched together at a strobe.** The textbook's TD4 fits everything into one 32-bit word so that values do not mix.
  Here there are several words, so writing "latch" to CTRL copies SAMPLES, CLOCKS, BUSY_MAX, LATE and OUT at once at the next strobe, and the reads return that copy.
- **CLOCKS wraps around.** It is 32 bits wide, so it returns to 0 after about 159 seconds at 27 MHz and about 40 seconds at 108 MHz (arithmetic). Use the difference of two reads.
- **The capture memory** is 98,304 bits for 4096 samples of 24 bits (arithmetic). The Tang Nano 20K has 828 Kbit of block SRAM ([note 08](08-only-the-stages-after-the-if-on-an-fpga.en.md)).
  4096 samples are 85 ms at 48 kHz.
- How MEM is read has to be built and checked. `hw_jtag_bus` captures the value 2 clocks after a write (rtl/hw-jtag.v),
  and it is not known whether the read latency of the block SRAM fits in that.

## Judging real-time operation (proposal)

"Runs in real time" here means that all three of the following hold.

| What is checked | Numbers read | Condition to pass |
| --- | --- | --- |
| The sample period is as designed | Difference of CLOCKS ÷ difference of SAMPLES between two latches | Exactly the designed number of clocks per sample |
| Every computation ends within the period | BUSY_MAX, LATE | LATE is 0. BUSY_MAX equals the value from simulation and is smaller than the number of clocks per sample |
| The answer computed at that speed is correct | CRC, MEM | Matches the integer model bit for bit (next section) |

- **For a linear circuit, BUSY_MAX is expected to be a single number fixed by the design.** When each circuit is synthesized on its own (A in [note 10](10-fpga-with-rewritable-circuits.en.md)),
  the computation of one sample takes "number of ticks × clocks per tick", whatever the input.
  So what the board shows is less "is there margin" and more "is it the same number as in simulation, with a matching answer".
- **Everything inside the circuit runs on one clock, so values counted by sample number from the restart should all be the same in simulation and on the board (estimate).**
  What only the board can show is whether the circuit placed and routed for that frequency really works.
  The textbook records a case where simulation was correct and the timing report of nextpnr passed, yet the board alone misbehaved ("Tool versions" in tests/fpga-hw/README.md).
- **The error of the crystal cannot be seen.** The FPGA counts itself with its own clock, so the three checks above pass even if the clock itself is off.
  As a coarse check, read SAMPLES twice a few seconds apart by the PC clock and see that the count per second is close to 48,000 (proposal).
  This is for catching large errors such as a wrong PLL multiplier, and its accuracy is not relied on.
  The textbook treats a comparison with the PC clock as a coarse check down to 2 %, and says not to use the WSL2 clock as a ruler ("What is not checked" in tests/fpga-hw/README.md).

### Making the sample strobe

**27 MHz ÷ 48 kHz = 562.5, which is not a whole number (arithmetic).** With the board's 27 MHz as it is, an integer divider cannot make a strobe of exactly 48 kHz. There are three options.

| Option | Clocks per sample | Open points |
| --- | --- | --- |
| 108 MHz from a PLL | 2250 | 8-10 of the textbook records making 108 MHz on the same board and counting it inside the FPGA. Whether the engine runs at 108 MHz is not checked |
| 54 MHz from a PLL | 1125 | 8-10 of the textbook has a table of the settings, but the only frequency counted on the board is 108 MHz |
| 562 clocks at 27 MHz | 562 (48,042.7 Hz) | The integer model has to run at the same rate. `simulate_fixed` is fixed at 48 kHz today and has no sample-rate argument |

With the estimate of 2 to 4 clocks per tick ([note 08](08-only-the-stages-after-the-if-on-an-fpga.en.md)), 32 ticks take 64 to 128 clocks, which is expected to fit in the period with any of the options.

### Two kinds of shortage

| What runs short | What happens | Does this method see it |
| --- | --- | --- |
| Time (clocks) | The next strobe comes before the computation ends. It is no longer real time | Yes (LATE and BUSY_MAX) |
| Number of ticks | C and L advance their state before the waves settle, and the output lags ([note 06](06-concerns-and-improvements.en.md)) | No. The integer model with the same number of ticks lags by the same amount, so the two match |

Whether the number of ticks is enough is checked on the reference-model side (computing with more ticks, comparing with LTspice; what the current tests do).
To watch it on the board, add the proposal of note 06 (output the largest change of the waves in the last tick) as a register. The integer model does not output that number yet.

## Checking the answer: a bit-for-bit match with the integer model (proposal)

- **The counterpart is `simulate_fixed`.** Run it with the same circuit, input sequence, number of ticks, word width and rounding as the FPGA, and compare the output integers. The allowed difference is 0.
- **A long span uses a CRC.** Writing N to CRC_END and restarting makes the FPGA close the CRC of the output just before sample N. The PC computes the CRC of the same N samples and compares.
  The engine keeps running past sample N.
- **A short span is captured and read.** On a mismatch, this shows from which sample the output differs. A CRC alone only shows that it differs.
- **The integer model is slow.** 4096 samples × 32 ticks of the bridge circuit (7 parts) took 1.8 seconds (measured; Python 3.13, numpy 2.5).
  That is about 21 seconds per second of audio, and about 3.5 minutes for the CRC of 10 seconds (arithmetic). Expected values of long spans are better computed once and kept (proposal).
- **A bit-for-bit match shows that the circuit in the FPGA computes the same as the integer model.** Whether the integer model itself is right is the job of the current tests (comparison with the floating-point model and LTspice), and the hardware test does not look at it.
- **The integer model handles linear parts only.** Circuits with diodes and transistors need the integer computation to be decided first (the remaining work in notes 06 and 10).

## Using JTAG in automated tests (proposal)

The tool a person types into and the automated tests use the same JTAG port and the same functions on the PC side. The shape is borrowed from the textbook as it is.

```mermaid
---
title: Fig. 12-2 Three levels of tests go through the same judging function. Only the board level needs a board (proposal)
---
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
    M["Integer model<br>(simulate_fixed)"] -->|expected values| J
    subgraph L["What it connects to (the same one-line protocol)"]
        direction LR
        A["1. Fake counterpart<br>(Python alone)"]
        B["2. Verilog simulation<br>(GW_JTAG model)"]
        C["3. Board<br>(OpenOCD and JTAG)"]
    end
    A --> J["Judging function<br>period, on time, bit-for-bit match"]
    B --> J
    C --> J
    J --> R{"Result"}
    R --> P["Pass (0)"]
    R --> N["Fail (1)"]
    R --> E["Cannot measure (2)"]
```

| Level | Counterpart | What it shows | Where it runs |
| --- | --- | --- | --- |
| 1 | A fake counterpart that returns fixed numbers | That the judging function correctly rejects a nonzero LATE, a different CRC and another build ID | pytest. Runs in CI |
| 2 | The same Verilog run in iverilog, read through the `GW_JTAG` model | Register addresses and fields, how the counts work, the bit-for-bit match with the integer model. The expected BUSY_MAX is also fixed here | pytest. Skipped when iverilog is missing |
| 3 | Tang Nano 20K | That the circuit placed and routed for that frequency returns the same numbers. The real-time judgment | Only on a machine with the board connected. Not in CI |

- **One run on the board:** synthesize → program the SRAM → check the build ID and the circuit ID at addresses 0 to 2 → restart with CTRL → wait a fixed number of seconds →
  latch and read the counts → judge. If the build ID differs, the result is "cannot measure", so that a circuit left from before never passes (the shape of the textbook's run.py).
- **Keep "cannot measure" apart from "fail".** OpenOCD not connecting, or another circuit running, says nothing about whether the circuit is good.
- **The test job of the current CI (`.github/workflows/ci.yml`) installs numpy, pytest and ruff, and has no iverilog.**
  Running level 2 in CI means adding iverilog to CI. Whether to add it is not decided.
- The board test uses programming and JTAG, so two of them cannot run at once on one board. The textbook's run.py takes a lock on the board before it runs.

### Deliberately broken circuits

For every judgment, prepare one broken circuit that should fail it, and see that it fails. Trust a pass only after that (the shape of the textbook's `--broken`). Proposed ways to break it:

| How it is broken | Judgment that should fail |
| --- | --- |
| Change a net coefficient by 1 LSB | The CRC and the bit-for-bit match of the captured samples |
| Set the number of ticks to one that does not fit in the period | LATE and BUSY_MAX |
| Change the divider by 1 clock | Difference of CLOCKS ÷ difference of SAMPLES |
| Change the PLL multiplier | The coarse comparison with the PC clock |

## Finding the cause of a mismatch (not a real-time check)

When the bit-for-bit match breaks, switch with CTRL to the mode that stops and advances one tick at a time, read the net voltages and the waves after every tick, and line them up with `_tick` of the integer model (proposal).
This shows the first tick that differs, and which part or net it is. It is the same way of reading as the textbook's TD4 debugger, which advances one instruction at a time and compares with a Python model.

**This way of reading does not run in real time.** A match here is no evidence that the circuit runs in real time. The order is: the real-time judgment first, and one tick at a time only when it breaks.

## Cautions when using JTAG (records in the textbook)

All of these are written in the textbook's tests/fpga-hw/README.md, rtl/hw-jtag.v and 11-22.

- **An FPGA has only one `GW_JTAG`.** It cannot be used together with Gowin's logic analyzer (GAO). It cannot be used at the same time as programming (openFPGALoader) either.
- **Put the JTAG clock (TCK) on a `BUFG`, and capture the inputs on the falling edge.** Without either one, bits were corrupted depending on placement. The nextpnr report passed.
- **The versions of nextpnr and gowin_pack changed how the board behaved.** The TD4 debugger misbehaved on the board alone with nextpnr from OSS CAD Suite 2026-10-14, and worked with the 2026-12-15 version. Yosys is used at the 2026-10-14 version (0.70+16).
- **The FPGA cannot send.** The PC comes to read. While running, only the value at the moment of the read can be seen. Values of every sample are captured inside the FPGA or folded into a CRC.
- **Using OpenOCD makes the serial port on the JTAG side (`/dev/ttyUSB0`) disappear until the USB cable is plugged in again.** The UART side and programming are not affected.
- **Only the SRAM is programmed.** Cycling the power brings back the original circuit.
- **Measuring over JTAG alone leaves the UART of the circuit free.** That leaves room to send sound or logs over the USB serial port later (8-26 of the textbook uses the UART and JTAG separately over one USB cable).

## Not checked yet

- The whole method of this note. Neither the circuit nor the test tools have been written.
- Whether `hw_jtag_bus` works when synthesized together with the engine of this repository. Every use read in the textbook connects it to the board's 27 MHz clock. No use on a PLL clock was found.
- At what frequency the engine runs, and how many clocks one tick takes. The 25 to 75 M ticks/s of note 08 is still an estimate.
- Whether the open-source tools (Yosys and nextpnr) use the 18 × 18 multipliers and the block SRAM from the way the engine is written.
- How long it takes to read 4096 words over JTAG. The textbook's tool exchanges 2 IR scans and 2 DR scans per word.
- How small a speed difference the comparison with the PC clock can find.
- Whether the same JTAG port works in a circuit built with Gowin EDA (the vendor's tool). The textbook's records are with the OSS CAD Suite only.
- Circuits with diodes and transistors. The integer model to compare with does not exist yet.
- Signals that leave the board (a DAC or sound). The method of this note sees only numbers inside the FPGA.

## Next steps (proposal)

1. Fix the input generator as an integer table, and make it possible to give `simulate_fixed` the same sequence. Also decide how to make the sample strobe (the three options above).
2. In the tool that generates Verilog from a netlist ("Next steps" in note 10), provide the port that connects the measuring circuit and `hw_jtag_bus`.
3. Write levels 1 and 2 of the automated tests. Without a board, they can check the register layout and the bit-for-bit comparison.
4. Run one linear circuit (such as the bridge circuit) on the board. Trust a pass only after seeing the four `--broken` circuits fail.

## References

- [tests/fpga-hw/README.md of tommie-circuit-workbook](https://github.com/tommie-jp/tommie-circuit-workbook/blob/main/tests/fpga-hw/README.md) — the hardware test tools for the Tang Nano 20K: the JTAG window, the TD4 debugger, tool versions, what is not checked
- [11-22 Stopping the TD4 over JTAG and looking inside (same repository)](https://github.com/tommie-jp/tommie-circuit-workbook/blob/main/06-fpga/11-cpu/22-td4-jtag-debugger.md) — the steps for reading while running, the JTAG user instructions (IR 0x42 and 0x43), limits
- [rtl/hw-jtag.v (same repository)](https://github.com/tommie-jp/tommie-circuit-workbook/blob/main/tests/fpga-hw/rtl/hw-jtag.v) — the circuit of `hw_jtag_bus`, and the caution on how TCK is received
- [8-10 PLL (same repository)](https://github.com/tommie-jp/tommie-circuit-workbook/blob/main/06-fpga/08-fpga-board/10-pll.md) — the record of making 108 MHz from 27 MHz on a Tang Nano 20K
- [04-how-the-computation-works.en.md](04-how-the-computation-works.en.md) — computing with integers (word width and rounding)
- [06-concerns-and-improvements.en.md](06-concerns-and-improvements.en.md) — watching for a shortage of ticks (not started)
- [08-only-the-stages-after-the-if-on-an-fpga.en.md](08-only-the-stages-after-the-if-on-an-fpga.en.md) — resources of the Tang Nano 20K and the estimate of the tick rate
- [10-fpga-with-rewritable-circuits.en.md](10-fpga-with-rewritable-circuits.en.md) — synthesizing per circuit (A), and the next steps
