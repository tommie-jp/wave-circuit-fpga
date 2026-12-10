# Building an FPGA whose circuit can be rewritten

English translation of [10-回路を書き換えられるFPGAの作り方の検討.md](10-回路を書き換えられるFPGAの作り方の検討.md). The Japanese note is the original.

Written: 2026-12-11

In [09-strengths-and-weaknesses-vs-sdr.en.md](09-strengths-and-weaknesses-vs-sdr.en.md), the strength of WDF was put as "edit the schematic, and that circuit runs in real time".
That note left open whether the FPGA is synthesized again for every edit. This note compares the candidate ways to build an FPGA whose circuit can be rewritten, and decides which one to build.

## Goal

- When the netlist (part types, values, connections) is rewritten, run that circuit in real time without synthesizing the FPGA again.
- Change part values (knobs) while the circuit runs.
- The target is audio-band circuits (48 kHz, 32 ticks). The board is the Tang Nano 20K.

## Conclusion

- **Addendum (2026-12-11): the first choice is now A (synthesize per circuit).** The comparison below and the original conclusion are kept as they were.
  From the comparison in this note, the points that support choosing A are these.
  - It has the largest speed margin (25 to 75 M ticks/s; 16 to 50 times the 1.54 M ticks/s that audio needs).
  - It does not have the biggest problem of C (the wiring that reconnects pins to nets). Only the wiring the circuit needs is built.
  - Prior work (Alshaya et al.) runs with the same flow (build an FPGA circuit per circuit from the netlist).
  - The aim of this project is a proof of concept (PoC) of the method, so the effort of synthesizing again for every circuit change is acceptable.
- **The original conclusion chose "fixed slots + configuration registers" (C below).** A fixed number of compute units for parts and pins are laid out, and the connections and coefficients are given in registers. Synthesis happens only once, and the upper limit on circuit size is fixed at synthesis time.
- **Keeping the netlist in memory and computing it in order on one pipeline (B) is not enough for audio on the Tang Nano 20K.** The common-emitter amplifier (21 pins) runs at about 1.39 M ticks/s, short of the 1.54 M ticks/s needed (estimate). With 2 to 4 pipelines it gets there, but it then moves closer to C.
- **Note 09's "keeping the netlist in memory is likely enough for audio" was too optimistic.** The 16 to 50 times margin assumes everything is computed in parallel. Computing in order on one pipeline is slower by the number of pins.
- **Changing a part value needs division**. Changing a part value changes its port resistance, and the coefficients of the nets around it have to be computed again. This is not done inside the FPGA. A PC or a soft CPU computes them and writes them to registers at a sample boundary.
- Synthesizing per circuit (A) is fast, but every rewrite needs synthesis and programming. It is kept as the option for cases where speed matters most, as in RF.

## Technical research

### What one tick computes

Counted with the integer model ([wavesim/fixed_sim.py](../wavesim/fixed_sim.py)).

| Computation | Count | Multiplications |
| --- | --- | --- |
| Part (linear) | Once per part. Additions, subtractions and a 2-bit right shift | None (because the line resistance is half the port resistance) |
| Net sum | Once per pin | Once per pin (coefficient × wave) |
| Reflection from the net | Once per pin. A subtraction | None |
| Diode | Solves the Wright omega with Newton's method ([wavesim/diode.py](../wavesim/diode.py)) | A few. Integer computation not implemented |
| Transistor | Solves the 3 pins with Newton's method ([wavesim/bjt.py](../wavesim/bjt.py)) | Many. Integer computation not implemented |

So with linear parts only, the number of multiplications is set by the number of pins. The pin counts of the circuits at hand are below (counted from `two_pin_parts` and `transistors`).

| Circuit | Parts (of which transistors) | Nets (excluding GND) | Pins |
| --- | --- | --- | --- |
| Diode detector | 4 | 2 | 8 |
| Twin-T notch filter | 8 | 4 | 16 |
| Colpitts oscillator | 9 (1) | 4 | 19 |
| Astable multivibrator | 9 (2) | 5 | 20 |
| Common-emitter amplifier | 10 (1) | 6 | 21 |
| Schmitt trigger | 10 (2) | 7 | 22 |
| Medium-wave AM radio | 28 (2) | 11 | 58 |

### Three ways to build it

#### A. Synthesize per circuit (first choice, addendum)

Generate HDL from the netlist, lay out every part and net, and run them all at the same time.

```mermaid
---
title: Fig. 10-1 A. Synthesize per circuit — synthesize again for every circuit change
---
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
    NL["Netlist<br>(part types, values,<br>connections)"] -->|converted by a tool| V["Verilog<br>(one block per part<br>and per net)"]
    V -->|"synthesis, place and route<br>(every time, per circuit)"| BS["Bitstream"]
    BS -->|program| F
    subgraph F["FPGA (everything runs at the same time)"]
        direction LR
        P1["Part"] <--> N1(("Net")) <--> P2["Part"] <--> N2(("Net")) <--> P3["Part"]
    end
```

- Speed: 2 to 4 clocks per tick, 25 to 75 M ticks/s (estimate from note 08).
- Rewriting: needs synthesis, place and route, and programming. The time it takes has not been measured (only yosys 0.33 is at hand; neither nextpnr nor the Gowin tools are installed).
- Prior work: the FPGA WDF of Alshaya et al. builds an FPGA circuit per circuit from a SPICE netlist. They ran a crystal oscillator on a Virtex-7 at 600 MHz and computed samples at 18.75 MHz (32 clocks per sample).

#### B. Keep the netlist in memory and compute it in order on one pipeline

A small dedicated processor. The pin table (which net each pin connects to, coefficients) sits in BRAM, and one pin is fed per clock.

```mermaid
---
title: Fig. 10-2 B. Keep the netlist in memory — one compute pipeline, fed one pin at a time
---
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
    PC["PC"] -->|writes the pin table| M[("BRAM<br>pin table<br>(connected net, coefficient)")]
    M -->|one pin per clock| U["One compute pipeline<br>(multiply and add)"]
    U -->|net sums, waves| S[("BRAM<br>net voltages and waves")]
    S -->|next pass| U
```

- Rewriting: only the BRAM contents are rewritten. The upper limit on circuit size is set by the BRAM capacity and is hardly a concern.
- Prior work: OPAL-RT's eHS puts a general-purpose solver on the FPGA and sends the matrices that solve the circuit to the FPGA at simulation start. The 4th-generation documentation says there is "no need to rebuild with dedicated firmware for each application". Sets of part values (parameter sets) can be changed while running, without rebuilding.

Speed (estimate): one tick is "one pass for the net sums, one pass for the reflections", roughly 2 × number of pins + 3 × L clocks. L is the pipeline latency, assumed to be 10 clocks.

```graph
# Graph (tommie-fence graph fence)
title: Fig. 10-3 Pin count and speed
lang: en
x: Pin count pins 0..60
y: Speed tick/s log 300k..100M
lines:
  Lower bound, A estimate tick/s: 25M
  Lower bound, C estimate tick/s: 4M
  B (100 MHz, L = 10) tick/s: 100M/(2*x+30)
notes:
  - text above: Only B slows down with the pin count, and at 21 pins it falls short of audio
  - level 1.54M
  - mark 21
```

![Graph](out/graph/10-fpga-with-rewritable-circuits.en.svg)

The A and C lines are the lower ends of their estimated ranges (A: 25 to 75 M ticks/s, C: 4 to 8 M ticks/s). They are taken as constant regardless of pin count (within the range that fits).
The horizontal level line is the 1.54 M ticks/s that audio (48 kHz × 32 ticks) needs.

| Circuit | Clocks per tick | Speed at 100 MHz | Against 48 kHz × 32 ticks (1.54 M ticks/s) |
| --- | --- | --- | --- |
| Twin-T (16 pins) | 62 | 1.61 M ticks/s | Just reaches it |
| Common-emitter amplifier (21 pins) | 72 | 1.39 M ticks/s | Falls short |
| Medium-wave AM radio (58 pins) | 146 | 0.68 M ticks/s | Falls short |

The Newton's method work of the transistors is not included, so the real speed is lower still. With 2 to 4 pipelines it gets there, but it then moves closer to C.

#### C. Fixed slots + configuration registers (original first choice)

A fixed number (slots) of part compute units and pin multipliers are laid out. Registers give which pin connects to which net, and what each coefficient is.

```mermaid
---
title: Fig. 10-4 C. Fixed slots + configuration registers — synthesize once, choose connections with registers
---
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart LR
    PC["PC"] -->|connections and coefficients| R["Configuration registers"]
    subgraph F["FPGA (synthesized once)"]
        P["Part compute units<br>(fixed number)"] <--> X["Reconnection wiring<br>(multiplexers)"]
        X <--> N["Net compute units<br>(fixed number)"]
        R -.->|selects| X
    end
```

- Rewriting: only the registers are rewritten. Synthesis happens once, and a circuit larger than the slots does not fit.
- Number of slots: there are 48 multipliers, so with one per pin, up to 48 pins. Sharing each over 2 clocks gives up to 96 pins.
  The common-emitter amplifier (21 pins) and the Schmitt trigger (22 pins) fit either way. The medium-wave AM radio (58 pins) fits with sharing.
- Speed (estimate): with a sharing factor of 2, one tick takes 2 × 2 + 2 × L clocks. With L from 4 to 10, that is 12 to 24 clocks, or 4 to 8 M ticks/s at 100 MHz. That is 3 to 5 times the margin over 48 kHz × 32 ticks.
- **The biggest problem is the wiring that reconnects pins to nets**. If any pin can go into any net, every net needs a multiplexer that "chooses from all pins", which eats a lot of LUTs.
  There are two options. Set an upper limit on the number of pins per net (for example 8) to narrow the choice, or add up only the net sums in order from BRAM as in B. Whether either fits the Tang Nano 20K (20,736 LUT4s) has not been estimated yet.

#### Comparison table

| | A. Synthesize per circuit | B. Memory + one pipeline | C. Fixed slots + registers |
| --- | --- | --- | --- |
| What a rewrite needs | Synthesis and programming (time not measured) | Rewriting BRAM | Rewriting registers |
| Upper limit on circuit size | FPGA resources | BRAM capacity (large) | Slots fixed at synthesis |
| Speed (ticks per second) | 25 to 75 M | 1.39 M at 21 pins | 4 to 8 M |
| Audio (1.54 M ticks/s) | Enough | Not enough (enough with more pipelines) | Enough |
| Difficulty of building | Needs a tool that generates HDL from the netlist | Laying out the instruction stream | The reconnection wiring |

### Changing part values while running

- Changing a part value changes its port resistance (R for a resistor, T/2C for a capacitor, 2L/T for an inductor).
  The line resistance is half the port resistance, so it changes too. Then every coefficient of the 2 nets the part connects to (the ratio of the line conductances of each pin) changes.
- Computing the coefficients needs division. It is not done inside the FPGA. A PC or a soft CPU computes them and writes them to registers. Changing one knob writes only the pin coefficients of 2 nets.
- The write happens at a sample boundary. If a coefficient changes in the middle of the ticks, the waves of that sample do not settle.
- Whether the meaning of the stored state (`state`) holds when a capacitor or inductor value is changed while running has not been checked (not verified). The waveform with a value changed midway needs to be compared with LTspice using the reference model.

## Existing services

| Name | What it does | Relation to this note |
| --- | --- | --- |
| OPAL-RT eHS | Solves power-electronics circuits with a general-purpose solver on an FPGA. The matrices are sent as data, so nothing is rebuilt per application | Close to B. It targets switching circuits; amplification by transistors that bend continuously is outside its scope (note 05). The smallest step is 32 ns |
| Alshaya et al. (ISCAS 2016 and others) | Builds an FPGA WDF per circuit from a SPICE netlist | Exactly A |
| FPAA from Okika (formerly Anadigm) | An IC whose arrangement of real analog parts (switched capacitors) can be rewritten. Okika bought Anadigm in 2025, and it is still sold | Builds a "rewritable circuit" from real analog, not computation. It does not reproduce circuits at the transistor level |

## Differentiation / niche

- **Rewritable FPGA circuit computers** already exist for power electronics (eHS). None was found that targets circuits of continuously bending parts, such as transistor amplifiers or detectors.
- **FPGA WDF synthesized per circuit** has already been done by Alshaya et al. No form that can be rewritten without synthesis was found.
- So "rewriting a transistor circuit and running it in real time without synthesizing again" is open. The search, though, covered only a few queries.

## Next steps

Addendum (2026-12-11): since the first choice is now A, these 2 come first.

- Write the tool that generates Verilog from a netlist. Start with linear parts only (voltage source, R, C, L), and make it compute the same as the integer model ([wavesim/fixed_sim.py](../wavesim/fixed_sim.py)).
- Measure the time from synthesis to programming. Install the Gowin tools or nextpnr (for Gowin).

The 3 items listed at first are these. Items 2 and 3 are needed for A as well.

1. Estimate the reconnection wiring of C with the 2 options (an upper limit on pins per net; only the net sums in BRAM). Synthesize small slots with yosys and measure the LUT count.
2. Compare, using the reference model, the waveform with a part value changed midway against LTspice.
3. Decide the integer computation for diodes and transistors (table lookup; a fixed number of Newton's method iterations).

## References

- [OPAL-RT, eHS solver](https://www.opal-rt.com/solver-ehs/) — "the solver is general-purpose and rewritable", "parameter sets can be changed while running without recompiling", the upper limit on parts per FPGA
- [OPAL-RT, eHS Toolbox documentation (Main features)](https://opal-rt.atlassian.net/wiki/spaces/PFPET/pages/65672356/Main+features) — in the 4th generation, matrices are sent to the FPGA at start and no per-application firmware is needed. Documentation for an older version
- [Alshaya et al., Wave digital filter based analog circuit emulation on FPGA (ISCAS 2016)](https://ieeexplore.ieee.org/document/7527483) — the flow from a SPICE netlist to the FPGA. Only the abstract was read
- [Alshaya et al., FPGA crystal oscillator circuit emulation based on wave digital filter (Imperial College)](https://spiral.imperial.ac.uk/entities/publication/71413d31-4660-4857-818a-7cdf28f05795) — 18.75 MHz per sample on a Virtex-7 at 600 MHz. Read through a search-result summary
- [Okika Devices acquires Anadigm (Business Wire, 2025-04)](https://www.businesswire.com/news/home/20250422955924/en) — that FPAAs are still sold
- [Tang Nano 20K (Sipeed Wiki)](https://wiki.sipeed.com/hardware/en/tang/tang-nano-20k/nano-20k.html) — LUT4 count, programming to SRAM and to flash
