# Test plan: from single parts to the medium-wave AM radio

English translation of [13-部品1個から中波ラジオまでのテストの方針.md](13-部品1個から中波ラジオまでのテストの方針.md). The Japanese note is the original.

Written: 2026-12-20 (proposed fixes for the series capacitor and the inductor added on 2026-12-21)

A note on the plan for checking the circuit engine on the FPGA (Tang Nano 20K): which circuits to start from, and what to compare them with.
The medium-wave AM radio is not put on the board first. The tests start from a single part and grow in stages.

**This repository has no Verilog yet. None of the stages in this note has been tried on an FPGA.**
A number marked "measured" came from running the reference model (Python) on the spot while writing this note. It is not in a script or a test.
Where the note says "proposal", "estimate" or "open", the point is not decided or not tried.

## Goal

- **The aim is to get the same result as LTspice.** Check that this also holds at high frequencies and for equivalent circuits with parasitic elements added.
- The medium-wave AM radio is too hard as a first circuit, so start with **tests of one part at a time**: a resistor alone, a capacitor alone, an inductor alone, then a diode alone and a transistor alone.
- A single part is tested in two ways: **in series from the input to the output**, and **in shunt between the signal line and ground**.
- Use the same arrangement as measuring a part with a vector network analyzer (VNA), called the "virtual VNA" below. The input side and the output side are terminated in the same resistance Z0.
- Next, **several parts in series and several parts in parallel**. Then filters in the audio band.
- A real resistor starts to behave like a capacitor at high frequencies. A high-frequency stage is needed to see whether this can be computed too.
- This method can only do a transient analysis, so **only the transient analysis is compared with LTspice**. The checks that correspond to DC and AC are read from transient runs with a step and a sine.
- Generate the input inside the FPGA, run in real time, and connect no circuit outside the board. The PC talks over JTAG
  ([12-checking-real-time-operation-over-jtag.en.md](12-checking-real-time-operation-over-jtag.en.md)).

## Conclusion

- **The order of the stages is: fixture standards → one part (R, C, L) → several parts of one kind → mixed parts and audio filters → diode and transistor → high frequency and parasitics → the medium-wave AM radio.**
- **The comparison is split into three steps.** LTspice against the floating-point model with a tolerance, the floating-point model against the integer model with a tolerance, and the integer model against the FPGA with not one bit of difference.
  The first and second steps already exist in the same form in today's tests. The third does not exist yet.
- **Only the transient analysis is compared with LTspice.** The reason is that a transient analysis is all this method can do. The checks that correspond to DC and AC read the settled value, and the amplitude and phase, from the transient waveform of a step and of a sine.
  The LTspice results in the repository today are all transient too, and they start the same way (every source from 0 V).
- **Only R, C and L can be compared with the FPGA right now.** The integer model ([wavesim/fixed_sim.py](../wavesim/fixed_sim.py)) rejects diodes and transistors.
  Its sample rate is also fixed at 48 kHz, and it takes one input.
- **Even with one part, a series capacitor is not settled at 32 ticks (measured).** With the corner at 1 kHz it needs 131 ticks for 24-bit accuracy.
  The count grows as more parts are put in series. Shunt arrangements settled in 2 ticks however many parts there were.
  The proposed fix is a larger line resistance only for capacitors with no pin on ground ("Proposed fixes for the series capacitor and the inductor" below; 131 → 35 ticks in the floating-point model).
- **Some inductor cases exceed the 24-bit word with a 1 V input (measured).** The test inputs are chosen after the integer model has shown that they fit the word.
  Only the state of the inductor is large, so the proposed fix is to widen the word of the state register only (same section).
- **Changing Z0 does not change one bit of the integer model's answer if the part values are changed in the same ratio (measured).**
  Adding more Z0 values to the R, C and L tests checks nothing new. Z0 matters for diodes and transistors, and when comparing with real parts.
- **The amplitude and phase of a sine can be compared with the theoretical formula from 20 Hz to 16 kHz, once the frequency shift of the trapezoidal rule is put into the formula (measured).**
  Against the analog formula without the shift, the difference is 2 % at 4 kHz and 21 % at 12 kHz.
- **The medium-wave AM radio itself is estimated to be out of reach in real time on a Tang Nano 20K** ([note 08](08-only-the-stages-after-the-if-on-an-fpga.en.md)). What the last stage should be is open.

## What is decided and what is open

| Item | State |
| --- | --- |
| Start from tests of one part, each in series and in shunt | Decided |
| The virtual VNA arrangement (both sides terminated in the same Z0). Z0 is a parameter, and 50 Ω goes first | Decided |
| Split the comparison into three steps. Keep the LTspice results as files in the repository | Decided |
| Only the transient analysis (`.tran`) is compared with LTspice. The checks that correspond to DC and AC are read from transient runs with a step and a sine | Decided |
| Which Z0 values to prepare besides 50 Ω (600 Ω, 1 kΩ, a high value of 10 kΩ or more, a low value such as 8 Ω) | Open |
| The frequency points to test (the proposal in "Frequencies to test" below) | Open |
| Tolerances (LTspice against the floating-point model, the floating-point model against the integer model) | Open |
| The number of ticks for each circuit. Whether to run series arrangements with more than 32 ticks, or to change how the line resistance is chosen | Open. Proposals in "Proposed fixes for the series capacitor and the inductor" |
| What the FPGA does when a value exceeds the word (wrap around or saturate). Whether to widen the word of the state | Open. Proposals in the same section |
| Tests to add beyond the single-part ones ("Candidate tests to add" below) | Open |
| How to connect a transistor to the virtual VNA | Open |
| The values of the parasitic elements (such as 0.5 pF across a resistor) | Open. Placeholder numbers |
| What the last stage (the medium-wave AM radio) should be | Open |

## What is compared with what

```mermaid
---
title: Fig. 13-1 Three steps of comparison. The two on the left have a tolerance, the one on the right allows no bit of difference
---
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart LR
    LT["LTspice<br>(saved result files)"] <-->|"1. with a tolerance"| FL["Floating-point model<br>(float_sim.py)"]
    FL <-->|"2. with a tolerance"| FX["Integer model<br>(fixed_sim.py)"]
    FX <-->|"3. exact match"| FP["FPGA<br>(read over JTAG)"]
    TH["Theoretical formula<br>(S21 and so on)"] <-->|"with a tolerance"| FX
```

| Step | What is compared | How it has to match | Exists today? |
| --- | --- | --- | --- |
| 1 | LTspice and the floating-point model | With a tolerance. LTspice changes its time step by itself, so the results never match to the bit | Yes. The transient waveforms of 14 circuits are kept in [data/ltspice/](../data/ltspice/) and the tests compare against them. The tolerances of the 11 circuits in [tests/test_ltspice.py](../tests/test_ltspice.py) are 1 to 30 mV per circuit (80 mV for the medium-wave AM radio) |
| 2 | The floating-point model and the integer model | With a tolerance. They differ by the rounding of fixed-point numbers | Yes. [tests/test_fixed_sim.py](../tests/test_fixed_sim.py) compares them on two bridge circuits (20 µV and 250 µV) |
| 3 | The integer model and the FPGA | Exact match. The allowed difference is 0 | No. A proposed method is in [note 12](12-checking-real-time-operation-over-jtag.en.md) |

- **The high-frequency tests and the equivalent-circuit tests belong to step 1.** The integer model and the FPGA can only be compared at 48 kHz today.
- **The theoretical formula is compared as well.** The answer of the virtual VNA arrangement can be written as a formula, so whether the model is right as a circuit can be seen without running LTspice.
- **A match in step 3 does not mean the circuit's answer is right.** An output computed with too few ticks still matches the integer model run with the same number of ticks ("Two kinds of shortage" in note 12).
  Whether the answer is right as a circuit is seen in steps 1 and 2 and against the formula. So the number of ticks is decided on the Python side first.

### Only the transient analysis is compared with LTspice

This method computes by advancing time. The only thing it can do is a transient analysis. So **only the transient analysis (`.tran`) is compared with LTspice.**
Comparison with the DC analyses (`.op`, `.dc`) and the AC analysis (`.ac`) of LTspice is not part of the plan.

The checks that correspond to DC and AC are read from the transient waveform. The FPGA and the models on one side and LTspice on the other are read from the same waveform in the same way.

| What is checked | Input | What is read from the transient waveform |
| --- | --- | --- |
| What corresponds to DC | A step | The value after it has settled |
| What corresponds to AC | A sine | The amplitude and phase after it has settled |
| Transient | A step, a sine | The waveform itself |

- **The LTspice results in the repository today are all transient already.** All 14 netlists in [spice/](../spice/) use `.tran`, and none has `.ac`, `.op` or `.dc` (checked).
- **The conventions on the LTspice side follow what is there today.** Give the maximum time step (as in `.tran 0 3m 0 1u`; the audio circuits use 1 µs or 0.5 µs),
  stop LTspice from thinning out the waveform (`.options plotwinsize=0`), and write `Rser=0` on inductors. All 14 netlists are written this way (checked).
- **The 14 netlists all start the same way (checked).** Every source is at 0 V at time 0. A step rises over one 48 kHz sample, the supply voltage also rises from 0 V, and a sine starts from 0.
  No netlist uses the syntax that sets initial values (`uic`, `.ic`).
  On the model side, the states of C and L and the waves all start from 0. There is no way to give initial values (`simulate` in [wavesim/float_sim.py](../wavesim/float_sim.py), `simulate_fixed`).
  New netlists also start every source from 0 V.
- LTspice is said to find the DC operating point before a transient analysis (not checked in the LTspice documentation). If every source is at 0 V, that operating point is all zeros too, the same as the start of the models (estimate).
  If a supply is at, say, 9 V from the start, LTspice begins where the charging is over and the models begin empty, so the beginning of the waveforms does not match.
- **A sine is given to LTspice as the 48 kHz samples joined by straight lines (`PWL`).** Four netlists today (the detector, the clipper, the voltage doubler and the common-emitter amplifier) do this (checked). New tests do the same (proposal).
- **LTspice solves the analog circuit with a fine step, so it drifts from the trapezoidal rule at 48 kHz at high frequencies** ("Frequencies to test" below).
  Either the tolerance changes with frequency, or the sine given to LTspice is at the shifted frequency `fa = (fs/π)·tan(π·f/fs)` and the settled amplitude and phase are compared (proposal, not tried).
- The amplitude and phase are read after waiting for the output to settle, over a span of a whole number of periods. Low frequencies make the waveform long (one period is 50 ms at 20 Hz).
- **Diodes and transistors are compared the same way.** A transient analysis computes the behaviour at large amplitudes as it is, so the waveforms are compared for each input amplitude.
- The default series resistance of an LTspice inductor, and the parasitic elements that can be set on capacitors and inductors, were not checked in the LTspice documentation.

## The virtual VNA fixture

The part to be checked (the DUT) goes between the signal source and the load. The internal resistance of the source and the load resistance are the same value Z0.

```text
Series arrangement                      Shunt arrangement

Vs ─ Z0 ─ n1 ─ [DUT] ─ n2 ─┐            Vs ─ Z0 ─ n1 ───────┐
                           Z0                  │            Z0
                           │                 [DUT]          │
                          GND                 GND          GND
The output is n2                        The output is n1
```

In the netlist of this repository ([wavesim/netlist.py](../wavesim/netlist.py)) they are written as follows.

```python
series = (Part("Vs", "V", 1, 0, Z0), Part("X1", kind, 1, 2, value), Part("RL", "R", 2, 0, Z0))
shunt = (Part("Vs", "V", 1, 0, Z0), Part("X1", kind, 1, 0, value), Part("RL", "R", 1, 0, Z0))
```

- **The voltage source and its internal resistance are one part.** The value of a part of kind `V` is the internal resistance, and it must be positive. A voltage source with zero internal resistance cannot be written.
- **The load is an ordinary resistor part.** In the series arrangement, without a load no current flows and the part makes no difference at the output.
- **There is one input.** The integer model gives the same single voltage to every voltage source.

The transmission (S21 of a VNA) and the reflection on the input side (S11) come from the node voltages. Let Z be the impedance of the part.

| Quantity | How it is read | Series arrangement | Shunt arrangement |
| --- | --- | --- | --- |
| S21 | 2 × output voltage ÷ source voltage | 2·Z0 / (2·Z0 + Z) | 2·Z / (2·Z + Z0) |
| S11 | 2 × voltage of n1 ÷ source voltage − 1 | Z / (Z + 2·Z0) | −Z0 / (2·Z + Z0) |

- **The S21 formulas were checked on the integer model (measured).** The numbers in "One part" and "Frequencies to test" below are that check.
- **The S11 formula was checked for a series capacitor and a series inductor (measured).** At 500 Hz, 1 kHz and 4 kHz the difference from the formula was 0.00005 or less. The S11 of the shunt arrangement is the formula only; it was not run.
- **For lossless parts (C and L), |S11|² + |S21|² = 1.** At the same three frequencies the difference from 1 was 0.000004 or less (measured, 256 ticks).
  This checks that energy neither grows nor shrinks.

### The value of Z0

- **50 Ω goes first.** With the corner at 1 kHz the part values are as follows (arithmetic). They are larger than the values in ordinary audio circuits.

| Arrangement | Behaviour | Corner | Value at 50 Ω and 1 kHz |
| --- | --- | --- | --- |
| Series C | Passes the high side | 1 / (2π·2·Z0·C) | 1.59 µF |
| Shunt C | Passes the low side | 1 / (2π·(Z0/2)·C) | 6.37 µF |
| Series L | Passes the low side | 2·Z0 / (2π·L) | 15.9 mH |
| Shunt L | Passes the high side | (Z0/2) / (2π·L) | 3.98 mH |

- **For R, C and L, the value of Z0 itself has no effect on the computation (measured).** Z0 was changed to 8 Ω, 50 Ω, 600 Ω, 10 kΩ and 100 kΩ with the part values changed in the same ratio (inversely for C),
  and the output of the integer model did not change by one bit over all 500 samples (three circuits: series C, shunt L, series R).
  The reason is that the coefficients of a net are set by ratios of resistances alone.
- So to change how the digits are used with R, C and L, change **the ratio between the part and Z0** (the corner frequency, or the multiple of R), not Z0.
- **The value of Z0 matters in two cases.** Diodes and transistors (their voltage-current relation is set by absolute values), and comparison with real parts or a real VNA measurement.
- Whether to prepare a high value (10 kΩ or more) and a low value (such as 8 Ω) is open.

## The order of the stages

```mermaid
---
title: Fig. 13-2 The order of the stages. The top four can be compared with the FPGA using today's integer model
---
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
    S0["0. Fixture standards<br>(through, open)"] --> S1["1. One part<br>R, C, L in series and in shunt"]
    S1 --> S2["2. Several parts of one kind<br>in series, in parallel"]
    S2 --> S3["3. Mixed parts and<br>audio filters"]
    S3 --> S4["4. Diode, transistor<br>(after the integer computation is decided)"]
    S4 --> S5["5. High frequency and parasitics<br>(a step finer than 48 kHz)"]
    S5 --> S6["6. Medium-wave AM radio<br>(form is open)"]
```

| Stage | Circuits | Comparable with the FPGA (with today's models)? | What is missing |
| --- | --- | --- | --- |
| 0 | Through, open | Yes | Verilog and the JTAG port (needed at every stage) |
| 1 | One of R, C, L, in series and in shunt | Yes | Deciding the number of ticks for the series C |
| 2 | 2 and 4 parts of one kind, in series and in parallel | Yes | The number of ticks when parts are in series |
| 3 | RC, RL and LC combinations, the five linear circuits that exist today | Yes | Same as above |
| 4 | One diode, one transistor | No | The integer computation. Two inputs, for the supply and the signal |
| 5 | Equivalent circuits with parasitics, high frequency | No | Sample rates other than 48 kHz. The speed of the FPGA |
| 6 | Medium-wave AM radio | No | Everything in 4 and 5. Estimated to be too slow for real time |

At every stage the real-time criteria of [note 12](12-checking-real-time-operation-over-jtag.en.md) (the sample period, the number of late samples, exact match with the integer model) are checked together.

## Stage 0: fixture standards

This corresponds to calibrating a real VNA. The fixture itself is checked before a DUT goes in.

| Standard | Netlist | Expected value | Measured |
| --- | --- | --- | --- |
| Through | `Vs` and `RL` on the same node | S21 = 1 (the output is half the source) | With 0.5 V DC the output is exactly 262144 LSB (0.25 V). 2 ticks |
| Open (series arrangement) | `Vs` and `RL` on separate nodes with nothing between them | S21 = 0 | The output stays 0. The netlist passes validation |
| Short (shunt arrangement) | Cannot be written | S21 = 0 | A part value must be positive, so 0 Ω is rejected. A 0.01 Ω resistor runs (2 ticks) |

- A series 10 MΩ, close to an open, settled in 3 ticks (measured).

## Stage 1: one part (R, C, L)

The integer model (the default format: 24-bit word, 20 fraction bits, 17-bit coefficients) was run with Z0 = 50 Ω and the values for a 1 kHz corner.
1 LSB is about 0.95 µV. The "difference" is the largest difference, over 2000 samples, from the reference calculation (`simulate_mna`), which solves the equations of the whole circuit with the same trapezoidal rule at 48 kHz.
The inputs are a 0.5 V step and a 1 kHz, 0.5 V sine (a table of 48 integers).

| DUT | Ticks for 24-bit accuracy | Difference at 32 ticks (step) | Difference at 32 ticks (sine) | Word used by a 1 V step |
| --- | --- | --- | --- | --- |
| Series R 50 Ω | 25 | 0.7 LSB | 2.0 LSB | 19.7 bits |
| Shunt R 50 Ω | 2 | 2.7 LSB | 4.7 LSB | 19.0 bits |
| Series C 1.59 µF | 131 | 5474 LSB (5.2 mV) | 847 LSB (0.8 mV) | 21.0 bits |
| Shunt C 6.37 µF | 2 | 16.0 LSB | 9.9 LSB | 20.0 bits |
| Series L 15.9 mH | 6 | 11.6 LSB | 15.4 LSB | 24.9 bits (exceeds) |
| Shunt L 3.98 mH | 2 | 5.6 LSB | 7.2 LSB | 23.9 bits |

- **Every shunt arrangement settles in 2 ticks.** There is only one node.
- **Even the series R needs 25 ticks.** 32 ticks are enough.
- **The series C is not settled at 32 ticks.** The difference shrinks to 106 LSB at 64 ticks and 8 LSB at 256 ticks (step).
  For the amplitude of a 1 kHz sine, 32 ticks give a result 0.4 % too small ("Frequencies to test" below).
- What to look at in a single-part test (proposal): the settled value of a step, the amplitude and phase of a sine, every sample of the waveform, S11, and that the values fit the word. All are read from the transient waveform.

### The number of ticks for a series C changes with the corner

| Corner | 250 Hz | 500 Hz | 1 kHz | 2 kHz | 4 kHz | 8 kHz |
| --- | --- | --- | --- | --- | --- | --- |
| Ticks a series C needs (24-bit accuracy) | 498 | 254 | 131 | 70 | 39 | 24 |

- The lower the corner, the larger C is, and the smaller the port resistance of C (`T / (2·C)`) becomes against Z0. A small resistance joining two nets in series makes the waves settle slowly
  (the same as "circuits with a long series chain and no parts to ground are slow" in [note 04](04-how-the-computation-works.en.md)).
- **When the line resistance is chosen from the shape of the circuit, a series C settles in 2 ticks (measured, floating-point model).**
  This used the rule of [note 07](07-convergence-feedback-and-line-resistance.en.md) (`adapted_links`).
  The integer model, however, is fixed at "line resistance = half the port resistance" (so that a part computes with a 2-bit shift).
  Using line resistances chosen from the shape needs a multiplication in the part's computation ([note 06](06-concerns-and-improvements.en.md)).
- Running 256 ticks at 48 kHz takes 12.3 M ticks per second (arithmetic). That is inside the estimate for the Tang Nano 20K (25 to 75 M ticks per second, note 08), but the estimate has not been checked on a board.
- Whether to raise the number of ticks or to put the line-resistance rule into the integer model is open. The proposals are listed in "Proposed fixes for the series capacitor and the inductor" below.

### An inductor uses up the word

| Corner | 250 Hz | 500 Hz | 1 kHz | 2 kHz | 4 kHz | 8 kHz |
| --- | --- | --- | --- | --- | --- | --- |
| Series L, word used by a 1 V step (bits) | 26.9 | 25.9 | 24.9 | 23.9 | 22.9 | 21.9 |
| Shunt L, the same | 25.9 | 24.9 | 23.9 | 22.9 | 21.9 | 20.9 |

- A 24-bit word (20 fraction bits) holds up to ±8 V. The state of an inductor is about "port resistance (`2·L / T`) × current", far larger than the node voltage
  (the same point as today's test `test_inductor_state_swings_far_beyond_the_node_voltage`). Halving the corner adds one bit.
- With a 0.5 V input, the series L with a 1 kHz corner fits in 23.9 bits (measured).
- **The integer model computes with 64-bit integers and does not wrap around when a value exceeds the word.** That it exceeded is only reported by `FixedResult.overflowed`.
  If the FPGA wraps at 24 bits, it stops matching the integer model from that point on.
- So **the test inputs are chosen after checking that `overflowed` is false in the integer model (proposal).**
  Deciding whether the FPGA wraps or saturates on overflow, and putting the same behaviour into the integer model, is open.

## Stage 2: several parts of one kind

The parts were split so that the combined value is the same as in stage 1 (two 25 Ω in series for 50 Ω, and so on). The conditions are the same as in stage 1.

| DUT | Ticks for 24-bit accuracy | Difference at 32 ticks (step) | Difference at 64 ticks (step) |
| --- | --- | --- | --- |
| Series R, 25 Ω × 2 | 82 | 401 LSB (0.4 mV) | 1.7 LSB |
| Series R, 12.5 Ω × 4 | 313 | 43178 LSB (41 mV) | 8000 LSB (7.6 mV) |
| Parallel R, 100 Ω × 2 | 2 | 1.3 LSB | 1.3 LSB |
| Parallel R, 200 Ω × 4 | 2 | 6.7 LSB | 6.7 LSB |
| Series C, twice the value × 2 | 471 | 95060 LSB (91 mV) | 34471 LSB (33 mV) |
| Parallel C, half the value × 2 | 2 | 16.0 LSB | 16.0 LSB |
| Series L, half the value × 2 | 13 | 5.3 LSB | 5.3 LSB |
| Parallel L, twice the value × 2 | 2 | 5.6 LSB | 5.6 LSB |

- **Parts in parallel take 2 ticks however many there are. Parts in series take more ticks as their number grows.** A series R takes 25 with one part, 82 with two and 313 with four. A series C takes 131 with one and 471 with two.
- **Parts in series hit the weakest point of this method.** Kept at 32 ticks, four series resistors are off by 41 mV and two series capacitors by 91 mV.
- With the line resistance chosen from the shape, four series resistors settled in 5 ticks and two series capacitors in 4 ticks (measured, floating-point model).
- **A test against one part of the combined value is possible.** The parallel C (half the value × 2) gave an output that did not differ by one bit from the single part (measured: 500 samples of a 1 kHz sine, 64 ticks).
  Parts split in series do not match the single part until there are enough ticks.

## Stage 3: mixed parts and audio filters

LC combinations with the resonance at 1 kHz were put into the virtual VNA (Z0 = 50 Ω, 0.25 V input).

| DUT | Behaviour | Ticks for 24-bit accuracy | Difference at 32 ticks (sine) | Difference at 64 ticks (sine) |
| --- | --- | --- | --- | --- |
| L and C in series, in the series arm | Passes 1 kHz | 244 | 1789 LSB (1.7 mV) | 217 LSB |
| L and C in parallel, in the series arm | Stops 1 kHz | 133 | 842 LSB (0.8 mV) | 121 LSB |
| L and C in parallel, in the shunt arm | Passes 1 kHz | 2 | 35.6 LSB | 35.6 LSB |
| L and C in series, in the shunt arm | Stops 1 kHz | 5 | 31.9 LSB | 31.9 LSB |

After that, the circuits of today's tests can be used as they are. All are linear and the integer model handles them. Their LTspice transient waveforms are already saved.

| Circuit | Definition | What it is |
| --- | --- | --- |
| RC ladder, 3 sections | `RC_LADDER_3` | Three sections of a series 1 kΩ and a shunt 100 nF |
| Twin-T notch filter | `TWIN_T` | Stops 1.59 kHz. A circuit with loops |
| LC low-pass filter (5th order) | `LC_LOWPASS_5` | A 5 kHz Butterworth, terminated in 50 Ω at both ends. The virtual VNA arrangement itself |
| Bridge circuit | `BRIDGE` | A shape that cannot be reduced to series and parallel |
| Ringing bridge circuit | `RINGING_BRIDGE` | Rings at about 1.6 kHz. Uses almost all of the 24-bit word |

- One section of the RC ladder (`rc_ladder(1)`) settled in 7 ticks, and with 8 ticks or more the difference from the reference was 21 LSB or less (measured).
- What to look at in the filter stage (proposal): the amplitude and phase around the cutoff frequency, the waveform of the step response, and the difference from the saved LTspice waveform.

### Candidate tests to add (open)

| Candidate | What it shows | Possible with this model? |
| --- | --- | --- |
| Reversing the part | R, C and L give the same answer, a diode does not | Yes. In the integer model, though, the results do not match to the bit. Reversing a series C differed by up to 14 LSB, and a shunt L by 3 LSB (measured). The likely cause is that the rounding is not symmetric between positive and negative |
| Changing the amplitude | R, C and L scale in proportion, diodes and transistors do not | Yes. Doubling the amplitude with a shunt C left a deviation from proportionality of up to 11 LSB (measured) |
| Reflection (S11) | The voltage on the input side | Yes. Read n1 |
| Extreme values | Overflow and accuracy. Ratios such as 10 Ω and 10 MΩ | Yes. Whether 17-bit coefficients are enough is not checked (note 06) |
| Running a lossless LC for a long time | That the amplitude neither grows nor shrinks | Not as it is. A voltage source always has an internal resistance, and there is no way to give the state an initial value. The closest checks are "the squared magnitudes of S11 and S21 add up to 1" and today's test `test_nothing_accumulates_after_the_signal_stops` |
| L, T and π sections | Combinations of two or three mixed parts | Yes |

## Frequencies to test (proposal)

- **DC:** a step input.
- **Sine:** 11 points at 20, 50, 100, 200, 500, 1 k, 2 k, 4 k, 8 k, 12 k and 16 k Hz. Each divides 48 kHz exactly, so one period is a whole number of samples (from 2400 down to 3).
- Every frequency is a multiple of 10 Hz, so one sine table of 4800 entries, read with a different stride, gives all 11 points (proposal).
- The input is fixed as a table of integers. If the rounded `math.sin` of Python and the table in the FPGA differ by even 1 LSB, the exact-match comparison is impossible (note 12).

The trapezoidal rule makes high frequencies look lower ("How the correction (prewarp) works" in [note 08](08-only-the-stages-after-the-if-on-an-fpga.en.md)).
The model's answer to a sine of frequency `f` equals the analog circuit's answer at `fa = (fs/π)·tan(π·f/fs)`.
A shunt C (1 kHz corner, Z0 = 50 Ω) was run at 0.5 V and 32 ticks, and S21 was computed (measured).

| Frequency | Samples per period | Frequency shift (fa ÷ f) | Measured \|S21\| | Difference from the formula with the shift | Difference from the analog formula |
| --- | --- | --- | --- | --- | --- |
| 20 Hz | 2400 | +0.00 % | 0.99980 | 0.0000001 | 0.00 % |
| 100 Hz | 480 | +0.00 % | 0.99504 | 0.000002 | 0.00 % |
| 500 Hz | 96 | +0.04 % | 0.89438 | 0.00001 | −0.01 % |
| 1 kHz | 48 | +0.14 % | 0.70662 | 0.00002 | −0.07 % |
| 2 kHz | 24 | +0.58 % | 0.44518 | 0.00002 | −0.45 % |
| 4 kHz | 12 | +2.35 % | 0.23729 | 0.000009 | −2.16 % |
| 8 kHz | 6 | +10.27 % | 0.11264 | 0.000001 | −9.19 % |
| 12 kHz | 4 | +27.32 % | 0.06531 | 0.0000004 | −21.36 % |
| 16 kHz | 3 | +65.40 % | 0.03776 | 0.000001 | −39.47 % |

- **Against the formula with the shift, all 11 points were within 0.00002 in amplitude and 0.003 degrees in phase** (50 Hz and 200 Hz are left out of the table). A series L was about the same (0.00004 or less).
- So **the comparison with the theoretical formula works at every frequency once the shift is included.** Comparing directly with the analog formula or with the transient result of LTspice means changing the tolerance with frequency.
- **A series C run at 32 ticks does not match even the formula with the shift.** The amplitude was 0.4 % small at 1 kHz and 1.3 % small at 8 kHz, and the phase was off by 1 degree. At 256 ticks it is within 0.00002 (measured).
  Too few ticks show up in the sine test too.
- How to read the amplitude and phase (proposal): store the output in memory and read it over JTAG (note 12), and let the PC extract one frequency component from a span of a whole number of periods. At 20 Hz one period is 2400 samples, so many samples have to be stored.

## Stage 4: diode and transistor

**The integer model rejects diodes and transistors.** So this stage has nothing to compare the FPGA with yet. The order is as follows (proposal).

1. Decide the integer computation (the exponential function, a fixed number of Newton iterations; the remaining work of notes 06 and 10).
2. Compare the integer model with the floating-point model on single-part circuits (with a tolerance).
3. Compare the FPGA with the integer model by exact match.

The floating-point model can already run single-part circuits. A 2 V, 1 kHz sine was applied and the difference from the reference calculation was taken (measured).

| DUT | Z0 | 16 ticks | 32 ticks | 64 ticks | 128 ticks |
| --- | --- | --- | --- | --- | --- |
| Series diode (half-wave rectifier) | 50 Ω | 2.9 mV | 0.06 mV | 0.009 mV | 0.004 mV |
| Shunt diode (clips one side) | 50 Ω | 25.5 mV | 7.0 mV | 0.8 mV | 0.01 mV |
| Series diode | 1 kΩ | 0.04 mV | 0.01 mV | 0.01 mV | 0.009 mV |
| Shunt diode | 1 kΩ | 0.05 mV | 0.008 mV | 0.002 mV | 0.001 mV |

- **With a diode, the value of Z0 affects the number of ticks.** The line resistance of a diode is fixed at 500 Ω, which does not suit a 50 Ω fixture.
- **A transistor has three pins, so "series" and "shunt" do not apply as they are.** There are two proposals for the connection. Which to use is open.

| Proposal | Connection | Measured (the input is a triangle 0 → 2 V → 0, the supply is 9 V) |
| --- | --- | --- |
| Common emitter (corresponds to shunt) | The input to the base through 10 kΩ, the supply to the collector through 4.7 kΩ, the emitter on GND. The output is the collector | With the default 500 Ω line resistance, it was 8 V away from the reference even at 256 ticks. With the rule that matches each pin to what it faces (note 07), 61 mV at 64 ticks and 0.6 mV at 256 ticks |
| Emitter follower (corresponds to series) | The input to the base through 10 kΩ, the supply to the collector, the emitter to GND through 1 kΩ. The output is the emitter | With the default line resistance, 0.1 mV at 32 ticks and 0.004 mV at 64 ticks |

- A transistor circuit needs two inputs, the signal and the supply. The integer model has one today, so that has to be added too.
- In the common-emitter circuit the transistor saturates. The point in note 06, "with a uniform line resistance of 500 Ω, saturating circuits need 256 ticks or more", shows up with a single part.
- The comparison with LTspice uses the transient waveform. It is the same for small and large amplitudes ("Only the transient analysis is compared with LTspice" above).

## Stage 5: high frequency and parasitics

- **The models compute ideal parts only.** A resistor is just a resistor, the diode has no series resistance and no capacitance ([wavesim/diode.py](../wavesim/diode.py)), and the transistor has no capacitance either (note 09).
  Parasitic elements are written by adding parts as an equivalent circuit (a small C across a resistor, a small L in series, and so on). So this stage is an application of "combinations of several parts" in stages 2 and 3.
- **At a 48 kHz step this effect cannot be seen.** 0.5 pF is about 16 MΩ at 20 kHz. The corner of 1 MΩ and 0.5 pF is about 318 kHz, and about 3.2 MHz with 100 kΩ (arithmetic). 0.5 pF is a placeholder number.
- **With a finer step, today's models can compute it (measured).** A 1 MΩ resistor with 0.5 pF across it was put into the series arrangement with Z0 = 50 Ω and run at a 20 MHz step.

| Frequency | \|S21\| of the reference calculation | Formula for the resistor and capacitor in parallel | Formula for the ideal resistor alone |
| --- | --- | --- | --- |
| 20 kHz | 0.0001002 | 0.0001002 | 0.0001000 |
| 100 kHz | 0.0001048 | 0.0001048 | 0.0001000 |
| 400 kHz | 0.0001607 | 0.0001606 | 0.0001000 |
| 1 MHz | 0.0003321 | 0.0003297 | 0.0001000 |
| 4 MHz | 0.001455 | 0.001260 | 0.0001000 |

- The effect of the capacitance is visible from 100 kHz, and the result matches the formula up to 400 kHz. It is 0.7 % large at 1 MHz and 15 % large at 4 MHz because of the frequency shift of the trapezoidal rule at 20 MHz.
- The wave method (the floating-point model) matched this reference calculation within 0.01 % at 32 ticks. It needs 4 ticks to settle.
- **Two things are missing for comparing with the FPGA at this stage.** The sample rate of the integer model is fixed at 48 kHz.
  The other is speed: 20 MHz × 32 ticks is 640 M ticks per second, beyond the estimate for the Tang Nano 20K (25 to 75 M ticks per second) (arithmetic).
  1 MHz × 32 ticks = 32 M ticks per second is inside the estimate (note 08). Another way is to give up real time, run slowly and compare the answers only. Which to do is open.
- **Do not mix two different tests.**

| Test | What is compared | What it shows |
| --- | --- | --- |
| Model against model, model against FPGA | The equivalent circuit computed by LTspice, Python and the FPGA | That the same circuit is computed the same way |
| Model against real parts | The computed equivalent circuit and the values measured with a real VNA | That the equivalent circuit and the parasitic values represent the real part |

This plan covers the first row. The second row is separate work that needs real measurements.

## Stage 6: the medium-wave AM radio

- Today's model of the medium-wave AM radio (`SUPERHET`) runs at a 20 MHz step, and only the floating-point model can run it. It has three inputs (the signal, the local oscillator and the supply), two transistors and one diode.
- **Real time needs 1.28 G ticks per second for the whole radio, and 320 M ticks per second even for the stages after the IF alone.** The estimate for the Tang Nano 20K is 25 to 75 M ticks per second, which does not reach (note 08).
  A different circuit with the IF lowered to 50 kHz falls inside the estimate (same note).
- So one of the following has to be chosen for the last stage (open).
  - Give up real time, run slowly and compare the answers only.
  - Use a circuit with the IF lowered to 50 kHz.
  - Run in real time only the part after the detector, which needs only audio speed.
- Whichever is chosen, stage 4 (the integer computation of diodes and transistors) and stage 5 (steps other than 48 kHz) are needed first.

## Proposed fixes for the series capacitor and the inductor

Added on 2026-12-21. This section lists proposals for fixing the two problems found in stage 1. **All are proposals. None is in the integer model or on an FPGA.**
The numbers come from running the floating-point model on the spot (Z0 = 50 Ω, 1 kHz corner, 1 V input; the difference from the reference calculation is the largest over 600 samples).

### A series capacitor is not settled at 32 ticks

**The cause is that the line resistances do not match.** The line resistance of every part is fixed at "half the port resistance".
The port resistance of a series C with a 1 kHz corner (1.59 µF) is 6.5 Ω, far smaller than the 50 Ω on both sides. The error wave goes back and forth across C and shrinks only to 0.88 times per tick.
It is the same slowness of a series capacitor that appears in "Circuits that did not improve" in [note 11](11-fewer-ticks-with-per-part-rules.en.md).

| Proposal | Ticks for 24-bit accuracy | Difference at 32 ticks (step) | Difference at 64 ticks (step) | Computation in the part |
| --- | --- | --- | --- | --- |
| As it is now | 131 | 10.4 mV | 0.20 mV | A 2-bit shift |
| A. Only for capacitors with no pin on ground, make the line resistance 3.5 times the port resistance | 35 | 0.0001 mV | 0 | Shifts and additions (no multiplier) |
| A'. The same with 7.5 times | 28 | 0 | 0 | Same as above |
| B. Raise the number of ticks (the computation stays) | 131 | 10.4 mV | 0.20 mV (0.0001 mV at 128 ticks) | As it is now |
| C. Choose the line resistance from the shape of the circuit (`adapted_links` of note 07) | 2 | 0 | 0 | Needs multipliers |
| The constants of note 11 (`TUNED_PART_RULES`) | Not measured | 10.4 mV (no change) | 0.20 mV (no change) | As in note 11 |

**A is the recommended one.** B covers what remains.

- **In A, a part decides from its own pins alone.** "No pin on ground" means that neither of the two pins is connected to ground. A part knows whether its own pin is on ground.
  It does not look at the whole circuit, so it stays inside the rule of note 11 (a part decides from the information on its own pins).
  The other rule of note 11 (every part of the same kind uses the same constants in every circuit) is kept by splitting capacitors into two kinds, "to ground" and "no pin on ground".
- **A is not applied to capacitors to ground.** Making the line resistance of a shunt C (to ground) 3.5 times took it from 2 ticks to 50 ticks (measured).
  This is the same thing as in note 11, where setting the line resistance of every C and L equal to its port resistance made some circuits faster and others slower.
- **The computation of A needs only shifts and additions (the formulas were checked against one tick of the floating-point model).** With the line resistance at `m` times the port resistance,
  the factor of the amount a part adds to and subtracts from the waves is `m / (1 + 2m)`, and the factor when the state advances is `(1 − 2m) / (1 + 2m)`.

| m (line resistance ÷ port resistance) | Wave factor | State factor | Computation |
| --- | --- | --- | --- |
| 0.5 (now) | 1/4 | 0 | A shift only |
| 1.5 | 3/8 | −1/2 | Shifts and additions |
| 3.5 | 7/16 | −3/4 | Shifts and additions |
| 7.5 | 15/32 | −7/8 | Shifts and additions |

- **Whether to use 3.5 or 7.5 is open.** With one series C, 7.5 is faster. In the common-emitter amplifier, 7.5 raised the difference at 64 ticks from 0.05 mV to 0.61 mV (3.5 leaves it unchanged).
- Results of A on other circuits (floating-point model, difference from the reference calculation; a step for the virtual VNA circuits, the inputs of today's tests for the others):

| Circuit | Capacitors with no pin on ground | As it is now (32 ticks) | 3.5 times (32 ticks) | 7.5 times (32 ticks) |
| --- | --- | --- | --- | --- |
| Two series C | 2 | 181 mV (needs 471 ticks) | 0.82 mV (needs 77 ticks) | 0.08 mV (needs 81 ticks) |
| L and C in series, in the series arm | 1 | 8.7 mV (needs 244 ticks) | 0.008 mV (needs 55 ticks) | 0.009 mV (needs 59 ticks) |
| Twin-T | 2 | 0.005 mV | 0.001 mV | 0 |
| Voltage doubler | 1 | 39.7 mV | 0.10 mV | 0.32 mV |
| Common-emitter amplifier | 1 | 25.2 mV | 25.2 mV | 25.2 mV |
| RC ladder with 3 sections, bridge circuit | 0 | No change | No change | No change |

- The voltage doubler is a circuit that did not improve in note 11 (96 ticks); with A it shrank to 0.10 mV at 32 ticks.
  The 25.2 mV of the common-emitter amplifier is the difference in the first sample, when the supply switches on ([tests/test_ltspice.py](../tests/test_ltspice.py)), and A does not change it.
- **A does not fix everything.** It has no effect on a chain of series resistors (313 ticks with four), which has no C. Two series capacitors still leave 0.82 mV at 32 ticks, and 0.001 mV at 64 ticks. Those need B or C.
- **B rebuilds nothing but has a limit.** 128 ticks at 48 kHz is 6.1 M ticks per second (arithmetic). That is inside the estimate for the Tang Nano 20K (25 to 75 M ticks per second, note 08),
  but two series capacitors need 471 ticks, so chasing this with ticks alone has no end.
- **C is the fastest but heavy.** The line resistance becomes an odd value such as 8.6 times the port resistance, and the part's computation needs multipliers. It works only for circuits without loops (note 07).
  It decides by looking at the shape of the circuit, so it falls outside the rule of note 11. The factors could be computed before synthesis, but whether to treat it that way is not decided.
- Only the 8 circuits above were tried. The numbers 3.5 and 7.5 were picked from few circuits. Whether other circuits get slower was not checked.

### An inductor exceeds the 24-bit word

**The cause is that only the state of the inductor is large.** The state is "voltage + port resistance × current", and the port resistance of an inductor (`2·L / T`) is large.
The sizes for a 1 V step were measured in the floating-point model. The word (20 fraction bits) holds up to ±8 V.

| Circuit (1 kHz corner) | State of the inductor | Waves on the inductor's pins | Other waves |
| --- | --- | --- | --- |
| Series L 15.9 mH | 15.3 V | 4.1 V | 0.5 V |
| Shunt L 3.98 mH | 7.6 V | 1.9 V | 0.4 V |

| Proposal | Range that fits | Difference from the reference calculation (series L, 32 ticks, step) | What it needs |
| --- | --- | --- | --- |
| As it is now (24-bit word, 20 fraction bits) | ±8 V (exceeded) | 19.6 µV (the value computed with 64 bits) | — |
| A. Widen the word of the state register only (28 bits) | ±128 V for the state, ±8 V for the waves | 19.6 µV (the same answer as now) | The state register and its adders 4 bits wider |
| B. Reduce the fraction bits to 19 | ±16 V | 22.1 µV | Nothing. 1 LSB becomes 1.9 µV |
| B'. Reduce the fraction bits to 18 | ±32 V | 25.6 µV | Nothing. 1 LSB becomes 3.8 µV |
| C. Use a smaller input, test circuits with a higher corner | ±8 V as now | — | Nothing. This avoids the problem and does not fix it |

**A is the recommended one.** B stays as a way out that is available at once.

- **With A the multipliers are expected to stay as they are.** The state passes only through additions, subtractions and shifts inside the part (read from `_tick`). Only the waves pass through the multipliers of the nets, and the waves fit in ±8 V.
  The integer model computes with 64 bits, so the answer does not change by one bit. What changes is that the check for exceeding the word is split between waves and states (not started).
- **A has a limit too.** The waves on the inductor's pins are about a quarter of the state. Once the corner is lowered until the state passes about 30 V, the waves exceed ±8 V as well. From there B is needed.
- **B is the same as using a smaller input.** In circuits of R, C and L, dropping one fraction bit and halving the input are the same computation. With 19 bits there is little margin over 15.3 V.
- **Making the line resistance of the inductor smaller was dropped.** At one sixth of the port resistance, the waves on the pins fall from 4.1 V to 1.5 V, but the state stays at 15.3 V and the ticks rise from 6 to 21 (measured).
- **Whichever proposal is taken, a flag that reports an overflow is needed.** A flag that stays set once it is raised is added to the registers read over JTAG (the same form as "a sample has finished late" in STATUS of note 12; proposal).
  Whether the value wraps or saturates on overflow is decided too, and the same behaviour goes into the integer model.

## What was tried for this note and what was not

Tried (the reference models were run on the spot, with Python 3.13 and numpy 2.5):

- The through and the open of the virtual VNA fixture. One of R, C and L in series and in shunt. The output with five values of Z0.
- 2 and 4 parts of one kind, in series and in parallel. Four LC combinations. Reversing a part, and changing the amplitude.
- S21 at 11 sine points (shunt C, series L), a series C at 3 points, S11.
- One diode and one transistor (floating-point model). A resistor with a parasitic capacitance added (20 MHz step).
- The 14 LTspice netlists in the repository today (the kind of analysis, the step, how they start, how the input is given) and the tolerances of the tests were read.
- The proposed fixes: the ticks and differences with changed line resistances of capacitors (8 circuits), the constants of note 11, the sizes of the waves and the state of an inductor, and the integer model with other fraction bits.

Not tried:

- Anything on the FPGA. No Verilog and no test tool has been written yet.
- Running LTspice. No new LTspice result was produced for this note.
- The S11 of the shunt arrangement, the L, T and π sections, extreme values, and measuring the five existing linear circuits in the virtual VNA way.
- The integer computation with line resistances chosen from the shape. It was run in the floating-point model only.
- What the tolerances should be.
- Putting the proposed fixes into the integer model. Neither the integer computation of a capacitor with a changed line resistance nor a wider word for the state alone has been written.

## What to do next (proposal)

1. Put a function that builds the virtual VNA fixture, and the expected values of stages 0 to 3 (the S21 formulas, the frequency shift), into the tests of the reference models. They run without an FPGA.
2. Decide what to do about the number of ticks of the series arrangements and the word of the inductor ("Proposed fixes for the series capacitor and the inductor"). Put the chosen proposal into the integer model and check that the circuits of today's tests do not get slower.
3. Write the LTspice netlists of stages 0 to 3 and keep the transient results for a step and for a sine as files.
4. Fix the input generator (a step, and a sine made from the 4800-entry table) as tables of integers. Check in the integer model that the values fit the word.
5. Once the tool that makes Verilog from a netlist (note 10) and the JTAG port (note 12) exist, put the circuits on the FPGA in order, starting from the through of stage 0.

## Links

- [01-test-circuits.en.md](01-test-circuits.en.md) — the schematics of the existing circuits and the inputs given to LTspice
- [04-how-the-computation-works.en.md](04-how-the-computation-works.en.md) — the number of ticks and the shape of the circuit, the line resistance, computing with integers
- [06-concerns-and-improvements.en.md](06-concerns-and-improvements.en.md) — the number of ticks, the fixed-point word, the integer computation of diodes and transistors (remaining work)
- [07-convergence-feedback-and-line-resistance.en.md](07-convergence-feedback-and-line-resistance.en.md) — choosing the line resistance from the shape of the circuit
- [08-only-the-stages-after-the-if-on-an-fpga.en.md](08-only-the-stages-after-the-if-on-an-fpga.en.md) — the speed the medium-wave AM radio needs, the frequency shift of the trapezoidal rule and its correction
- [10-fpga-with-rewritable-circuits.en.md](10-fpga-with-rewritable-circuits.en.md) — how to build the FPGA, and what to do next
- [11-fewer-ticks-with-per-part-rules.en.md](11-fewer-ticks-with-per-part-rules.en.md) — constants that a part decides from the information on its own pins. Why a series capacitor is slow
- [12-checking-real-time-operation-over-jtag.en.md](12-checking-real-time-operation-over-jtag.en.md) — comparing the FPGA with the integer model over JTAG, the real-time criteria
