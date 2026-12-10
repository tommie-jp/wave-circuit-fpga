# Strengths and weaknesses of WDF compared with an ordinary SDR

English translation of [09-普通のSDRと比べたWDFの長所と短所.md](09-普通のSDRと比べたWDFの長所と短所.md). The Japanese note is the original.

Written: 2026-12-11

[08-only-the-stages-after-the-if-on-an-fpga.en.md](08-only-the-stages-after-the-if-on-an-fpga.en.md) studied running the second half of a radio as a WDF on an FPGA.
If the aim is just "run a radio on an FPGA", would an ordinary SDR (software defined radio) not be enough?
This note compares the two and sorts out what WDF can do that SDR cannot.

## Goal

- Set the strengths and weaknesses of this project's WDF (the method where parts and nets exchange waves) side by side with those of an ordinary SDR.
- In particular, list what SDR cannot do (or can do only with great effort) but WDF can.
- Use that as material to decide what this method should sensibly be used for.

## Conclusion

- **If the goal is to receive and demodulate radio signals, SDR is the right answer.** SDR wins by far on performance, amount of computation and cost.
  AM demodulation can be computed after decimating to about 48 kS/s, while WDF needs 1.28 G ticks/s for the whole radio, and 320 M ticks/s even for only the stages after the IF (note 08).
- The root of the difference is that **SDR writes the "function" of a receiver as equations, while WDF computes the "circuit" of a receiver from a netlist** (Fig. 9-1).
  SDR can in principle compute anything, so there is nothing "SDR cannot do in principle". The difference is whether each effect is turned into an equation and added by a person one at a time, or comes out of the circuit by itself.
- WDF suits cases where **you want to reproduce the behavior of a specific analog circuit (its quirks, distortion, faults, oscillation) in real time from a netlist**. When you want to run "that radio's circuit" rather than "the function of a radio".
- The weakness is the amount of computation. It is poor at high-Q, high-frequency circuits like a 455 kHz IF, and good at audio-band circuits (effects, amplifiers, low-IF circuits).
- **It can be used to reproduce historical circuits (the TR-55, Kilby's IC) and for education.** But the present transistor model has no capacitance and cannot show the quirks of the parts of that time. The TR-55 is a radio, so the wall of computation also remains.
- **For audio circuits, real time is quite likely.** 48 kHz × 32 ticks is 1.54 M ticks/s, which leaves a margin of 16 to 50 times on the Tang Nano 20K estimate if all parts and nets are computed in parallel. What remains is integer computation for the nonlinear parts, and putting it on the FPGA.
- **But to build a single effect unit, a real analog circuit or a DSP is enough.** The strength of WDF is that "when you edit the schematic, that circuit runs", and it pays off when used as a general-purpose device (education, prototyping).

## Technical survey

```mermaid
---
title: Fig. 9-1 SDR writes the function as equations, WDF computes the circuit
---
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
    subgraph SDR["Ordinary SDR"]
        direction LR
        A1["Antenna"] --> D1["ADC"] --> M1["Digital mixing<br>(equations)"] --> F1["Decimation, filtering, demodulation<br>(equations)"] --> O1["Audio"]
    end
    subgraph WDF["This project's WDF"]
        direction LR
        A2["Netlist<br>(parts and connections)"] --> C2["Parts and nets<br>exchange waves"] --> O2["Audio"]
    end
    SDR ~~~ WDF
```

### Points of comparison

| Point | Ordinary SDR | WDF in this repository |
| --- | --- | --- |
| What you write | algorithms for mixing, filtering and demodulation | parts and connections (netlist) |
| Amount of computation | small. With early decimation, AM demodulation needs only a few tens of kS/s | large. 1.28 G ticks/s for the whole radio (20 MHz × 64 ticks), 320 M ticks/s for only the stages after the IF (10 MHz × 32 ticks) |
| Performance as a receiver | good. Steep filters, receiving several channels at once, waterfall display, digital modulation | does not exceed the original circuit. The Q of the 455 kHz tuning and the transistor distortion both come out as they are |
| What sets the accuracy | the design of the algorithm | the coarseness of the step (corrected by prewarp) and the number of ticks. At 10 MHz × 32 ticks the audio difference is 2% (note 08) |
| Runs on cheap hardware | an RTL-SDR and a PC are plenty | on the Tang Nano 20K (estimate 25 to 75 M ticks/s), even the stages after the IF fall short by a factor of 4 to 13 |
| Effort to build | design a DSP for each function | draw the schematic and it runs. No DSP design needed |

The WDF numbers were checked here (notes 02 and 08). The SDR numbers are typical values read in the literature and were not run here.

### What WDF can do and SDR cannot

1. **It reproduces the quirks of a specific circuit as they are**
   Cross-modulation from transistor saturation, distortion of the diode detector, loading between stages, transients right after power-on, pulling of the local oscillator.
   In SDR they do not appear unless each one is turned into an equation and added. In WDF they appear if the parts are in the netlist.
   Here, on the medium-wave AM radio circuit (Fig. 20 of note 02, with the supply raised from 0 V to 9 V over 50 µs), the detector output at 20 MHz × 64 ticks differed from LTspice by 74 mV (5.4% of the 1.37 V audio swing).
2. **Changing a part value changes the behavior directly**
   Changing C7 from 1.22 nF detunes the tuning, and changing a resistor moves the bias. Part tolerances, broken parts (open, short) and the sound of an aged old radio can all be tried just by editing the netlist.
   To do the same with SDR, you must derive the mapping "part value to filter coefficient" yourself each time.
   However, changing values while running has not been tried yet (not verified).
3. **Circuits whose function is hard to write as equations also run**
   The astable multivibrator, Colpitts oscillator and Schmitt trigger of note 07. The way oscillation builds up from noise and the amplitude is limited by the transistor nonlinearity comes out of the circuit.
   An SDR's NCO only outputs an ideal sine wave and has none of this behavior.
4. **Connecting to real parts and replacing part of a circuit**
   As in the plan of note 08, the front end can be built from real parts and the back end can be a circuit on the FPGA.
   But the present form is one-way, only capturing a voltage with an ADC (Vif 50 Ω holds the input).
   A two-way connection that presents the input impedance of the FPGA side to the real circuit (measuring current, emulating impedance) has not been verified. Whether this really makes a difference from SDR is not yet known.
5. **It can be used as teaching material and to verify circuits**
   The same circuit as in LTspice runs in real time, and you can turn a knob and check by ear. An SDR is not a tool for showing how a circuit works.

### What SDR can do and WDF cannot

- Filters close to ideal (steepness not achievable with analog parts, linear phase).
- Capturing a wide band at once and receiving several stations at the same time. Viewing a spectrum or waterfall.
- Demodulating digital modulation (FT8, ADS-B and so on). There is no "original form" as a circuit, so writing it as a WDF makes no sense.
- Changing the receive bandwidth or the demodulation method just by switching software. With WDF the circuit has to be redrawn.

### Can it be used to reproduce historical circuits

Yes. But as it stands there are two walls. If the purpose is education, the point of running in real time is "being able to touch it on the spot".

#### Sony TR-55 (1955)

- A 5-transistor AM superheterodyne. A 2T51 for oscillator and mixer, two 2T52s for IF amplification, and a 2T53 and 2T12 for audio (as described by Radiomuseum and next.gr).
  The structure is almost the same as the medium-wave AM radio in Fig. 20 of note 02.
- **The wall of computation**: it is a whole radio, so like Fig. 20 it needs around 1.28 G ticks/s and does not reach real time on the Tang Nano 20K. The IF frequency of the TR-55 has not been checked yet.
- **The wall of the transistor model**: the present model ([wavesim/bjt.py](../wavesim/bjt.py)) has only the DC part, with no capacitance and no transit time.
  In note 02, this made the detector output about 8 times that of LTspice.
  Early germanium transistors lose gain at high frequencies. That roll-off is exactly the "quirk" of circuits of that time, so without it the reproduction is not historical.
  Data on the characteristics of the 2T51 and others is probably scarce, so they would have to be measured on real parts or estimated (not researched).

#### Kilby's first IC (1958)

- A phase-shift oscillator made on a small piece of germanium. The transistor, resistor and capacitor elements were connected with gold wires (as described by the Computer History Museum).
- A phase-shift oscillator is the same kind as the oscillator circuits of note 07, and a good target for WDF. The oscillation frequency was not given in the sources checked.
- However, the capacitor is a pn junction whose capacitance changes with voltage, and the resistor is the bulk germanium itself, with its value spread over space.
  Neither voltage-dependent capacitance nor distributed constants exist in the present model.

#### What real time means for education

Just listening to the sound only needs an offline computation, and LTspice can do that. Running in real time means two things.

- **Touching it on the spot**: turn the tuning knob, break a part or change a value, and the sound changes at once. Suited to museum exhibits and lab classes.
- **Connecting to real parts**: make the speaker or antenna coil of the period real. The two-way connection is not verified.

Parts and nets are the units of computation as they are, so what happens inside which part can be displayed directly. This form fits a use of "showing a circuit and letting people touch it".

### Is it practical in real time for audio circuits

There is margin in computation speed, and it is quite likely to be practical. What remains is computing the nonlinear parts in integers, and actually putting it on the FPGA.

The margin factors assume all parts and nets are computed in parallel (the estimate in note 08). In a design that computes them in sequence, they shrink by the number of pins ([10-fpga-with-rewritable-circuits.en.md](10-fpga-with-rewritable-circuits.en.md)).

| Condition | Required rate | Margin on the Tang Nano 20K estimate (25 to 75 M ticks/s) |
| --- | --- | --- |
| 48 kHz × 32 ticks | 1.54 M ticks/s | 16 to 50 times |
| 96 kHz × 64 ticks | 6.1 M ticks/s | 4 to 12 times |

- **Accuracy**: of the 10 circuits in note 02 (excluding the radio), most are within 1% of LTspice at 48 kHz and 32 ticks.
  The 3 that miss are the LC low-pass, the twin-T and the voltage doubler rectifier, and raising the ticks or the sample rate brings them in.
- **Circuit size**: with everything in parallel, 48 multipliers are not enough (note 08). Using the spare speed to time-share the multipliers would allow larger circuits. How large has not been estimated.
- **Aliasing distortion**: clippers and distortion amplifiers produce aliasing distortion if left at 48 kHz. It is safe to assume 2 to 4 times oversampling is needed. The 96 kHz row of the table is a rough guide for that.
- **What does not exist yet**: the integer model ([wavesim/fixed_sim.py](../wavesim/fixed_sim.py)) handles only linear parts.
  How to compute the exponential functions and Newton's method of diodes and transistors in integers is the largest remaining task. The FPGA speed is also an estimate and has not been checked on hardware.
- **Relation to competitors**: for something the size of a guitar effect, a PC CPU and chowdsp_wdf already run in real time.
  The reasons to use an FPGA are that the latency is one sample (about 21 µs at 48 kHz) without needing a PC, and that speed can be kept by going parallel as the circuit grows.

### Building a single effect unit needs neither WDF nor an FPGA

If the goal is to build a single guitar effect, building a real analog circuit or making it with a DSP fits better. There is almost no reason to run WDF on the Tang Nano 20K.

| Approach | Strengths | Weaknesses |
| --- | --- | --- |
| Real analog circuit | no computation needed. Real sound. Cheap | changing the circuit needs soldering. Parts vary |
| DSP (function written as equations) | light. Runs even on a microcontroller | circuit quirks must be turned into equations and added by a person one at a time |
| WDF on a microcontroller or CPU (chowdsp_wdf and others) | can be built from the circuit. Runs in real time at the size of an effect | gets heavy for large circuits |
| WDF on an FPGA (this project) | latency of one sample. Can be made parallel | large effort to build. Integer computation for nonlinear parts does not exist yet |

For circuits the size of an effect, even when you want WDF, a microcontroller or CPU is enough, and there is no role for an FPGA.

### Benefits of building with WDF

"Rewritable" is also true of DSP (just rewrite the firmware), so that alone is not a strength. The difference is **what gets rewritten**.

1. **What gets rewritten is the schematic itself**
   Change a part value or a connection, and it becomes another circuit as is. With DSP, the algorithm has to be rebuilt every time the circuit changes.
   Changing one resistor of a Fuzz Face, swapping a diode for an LED, adding a stage: all can be tried just by editing the schematic.
2. **It can do what real hardware cannot**
   Any part can get a knob. Parts can be broken (open, short). Variation can be set to 0, or made to vary on purpose.
   Parts that can no longer be bought (such as old germanium transistors with large unit-to-unit variation) can be made identically any number of times if there is a measured model.
3. **One device runs many circuits**
   There is no need to make a board for each circuit. In a sense, a "rewritable breadboard".

However, 1 to 3 can also be had with WDF running on a microcontroller. An FPGA is required in these cases.

- **The circuit is large**: running a whole analog synthesizer at the level of parts, for example. A scale a microcontroller cannot keep up with.
- **The frequency is high**: RF and IF circuits. But as note 08 shows, the Tang Nano 20K does not reach it.
- **Connecting to real parts with one sample of latency**: the two-way connection is not verified.

The value of this project is not in building one specific unit. It appears when it is used as "a general-purpose device where editing the schematic makes that circuit run in real time" (an educational device, or a tool for prototyping circuits).
It is reasonable to position the Tang Nano 20K as a prototype platform for checking that method.

### Does rewriting need the FPGA to be rebuilt (studied in note 10)

- **Fix the shape of the circuit at synthesis time**: parts and nets are laid out and run at the same time, so it is fast. In return, every change to the circuit means synthesizing again (a few minutes).
- **Put the netlist in memory**: make parts and nets general-purpose units of computation and compute them by time-sharing. The circuit can be changed just by rewriting data, but it is slower for that.

Note 10 compared them and chose the "fixed frame + configuration registers" between the two as the main candidate.
Addendum (2026-12-11): later, the main candidate was changed to the former, "fix the shape of the circuit at synthesis time" (A in note 10). The reason is given in the conclusion of note 10.
At first the view was "for audio there is a margin of 16 to 50 times, so the latter is enough too", but that was wrong. That margin assumes everything is computed in parallel; with the netlist in memory and computed in sequence in one stream, a common-emitter amplifier (21 pins) comes to about 1.39 M ticks/s, short of the required 1.54 M ticks/s (estimate).

## Survey of existing services

| Name | What it does | Difference from this project |
| --- | --- | --- |
| RTL-SDR + GNU Radio | the standard SDR that captures wideband IQ, decimates and demodulates | has no circuit. The function is written as a block diagram |
| chowdsp_wdf | a C++ library that computes audio circuits as WDF in real time. Used for virtual analog such as guitar effects | on a CPU, audio band. The circuit must be built as a tree, not in this project's form of "parts and nets that see only their lines" |
| Tube emulation plug-ins such as FreqTube FT1-EMU | emulate a real circuit at the level of parts and reproduce the flavor of its distortion (the maker says it matched a SPICE reference model) | audio band, and the goal is "the flavor of the sound". The RF and IF stages of radios are out of scope |
| Alshaya et al. (ISCAS 2016) | a WDF emulator on an FPGA (item 14 in [03-relation-to-sim-and-prior-work.en.md](03-relation-to-sim-and-prior-work.en.md)) | prior work. Details in note 03 |

The WDF strengths "changing a part value changes the behavior" and "the quirks of the circuit come out" are already products in the field of audio virtual analog.
On the other hand, no product or OSS was found that runs the RF and IF circuits of a radio at the level of parts in real time (within the search on 2026-12-11).

## Differentiation / niche

- **Audio-band circuits**: chowdsp_wdf and emulation plug-ins are already strong. The reasons to put it on an FPGA are little more than low latency and connecting directly to real parts.
- **Radio circuits (RF, IF)**: open. But the wall of computation is high, and the Tang Nano 20K does not reach it even for only the stages after the IF (note 08). A circuit with the IF lowered to 50 kHz, or a larger FPGA, is needed.
- **Replacing SDR**: no niche. If you want receiver performance, use SDR.

If something is built next, it makes sense to build it not as a "receiver" but as "a tool that plays a specific circuit in real time while changing part values".

## References

- [Chowdhury, chowdsp_wdf: An Advanced C++ Library for Wave Digital Circuit Modelling (arXiv 2210.12554)](https://arxiv.org/abs/2210.12554v1) — only the abstract was read. A library that computes WDF of audio circuits in real time
- [Chowdhury DSP (GitHub)](https://github.com/Chowdhury-DSP) — where chowdsp_wdf lives
- [GNU Radio wiki, Sample Rate Change](https://wiki.gnuradio.org/index.php/Sample_Rate_Change) — description of the blocks that lower the sample rate by decimation
- [GNU Radio wiki, AM Demod](https://wiki.gnuradio.org/index.php/AM_Demod) — the AM demodulation block. Audio is handled after decimating to around 48 kHz
- [Carl Laufer, The Hobbyist's Guide to the RTL-SDR](https://fenix.tecnico.ulisboa.pt/downloadFile/563568428876725/Carl%20Laufer%20-%20The%20Hobbyists%20Guide%20to%20the%20RTL-SDR.pdf) — maximum sample rate of the RTL2832U, 3.2 MS/s
- [Radiomuseum, Sony TR-55](https://www.radiomuseum.org/r/sony_sony_tr55_tr_55_tr_55.html) — the transistor line-up. The schematic itself was not viewed
- [next.gr, TR-55 Radio Sony schematic](https://www.next.gr/circuits/TR-55-Radio-Sony-schematic-l49247.html) — confirms the transistor line-up
- [Computer History Museum, 1958: All Semiconductor "Solid Circuit" is Demonstrated](https://www.computerhistory.org/siliconengine/all-semiconductor-solid-circuit-is-demonstrated/) — how Kilby's phase-shift oscillator was made. The oscillation frequency is not given
- [Wikipedia, Invention of the integrated circuit](https://en.wikipedia.org/wiki/Invention_of_the_integrated_circuit) — history of the invention of the IC
- [Sound On Sound, FT1-EMU news](https://www.soundonsound.com/news/ft1-emu-plug-freqport) — an example of tube emulation that emulates a circuit at the level of parts. Performance is only as described by the maker
