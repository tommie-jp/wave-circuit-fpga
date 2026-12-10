# Can the LTspice algorithm run in real time on an FPGA?

English translation of [05-LTspiceの計算方法をFPGAで実時間に回せるか.md](05-LTspiceの計算方法をFPGAで実時間に回せるか.md). The Japanese note is the original.

Written: 2026-12-10

A record of a study of whether the same computation as LTspice (nodal equations + Newton's method + sparse LU decomposition + variable time step) can be put on an FPGA,
using the medium-wave AM radio (Fig. 20, [01-test-circuits.en.md](01-test-circuits.en.md)) as the example.
It also records how this compares with the method of this repository (parts and nets exchange waves).

## Goal

- This repository tries to run circuits in real time on an FPGA with a wave method that has no matrix.
  The question to check is whether simply putting the LTspice computation on an FPGA as it is would do the job.
- The example is the medium-wave AM radio. It needs a time step about 2 orders of magnitude finer than an audio-band circuit, and it contains transistors,
  so it suits looking at the limits of a method.

## Conclusion

- **Not in real time, it fits.** There is research that speeds up the SPICE device model evaluation and the sparse matrix solve on an FPGA.
  But the speedup is only about 2.8 times a CPU on average, far from real time ([1] [2]).
- **To run in real time, break LTspice down into "a fixed-step nodal method" instead of keeping it as it is.** Drop the variable time step,
  factor the matrix of the linear part in advance, and solve only the nonlinear devices as a small problem.
  Power electronics HIL (such as OPAL-RT's eHS) takes this form, with time steps of a few tens of ns to a few µs ([4] [5]).
- **In the audio band (48 kHz), both the fixed-step nodal method and the wave method run in real time.** One sample has 20.8 µs,
  which is about 4000 clocks on a 200 MHz FPGA.
- **For the medium-wave AM radio, device-level real-time computation does not pay off with either method.**
  Even with a 20 MHz step, a 5.4% difference from LTspice remains, and one step has only 10 clocks at 200 MHz.
  Newton's method for the nonlinear devices does not fit in that (estimate, not verified).
- **To run an AM radio on an FPGA, the realistic way is a mix: the linear stages as DSP (IIR filters), and only the nonlinear stages solved as devices.**

## Technical survey

### What LTspice does in one step

Organized from the explanation by Engelhardt, the author of LTspice [3], and from how SPICE is generally built. The internals of LTspice are not published, so the details are unconfirmed.

1. Build the nodal equations of the whole circuit (modified nodal analysis, MNA). The unknowns are the net voltages and the currents of voltage sources and inductors.
2. If there are nonlinear devices, solve again and again by Newton's method until it converges. Each pass does a sparse LU decomposition and forward and back substitution.
   LTspice generates its own sparse matrix solver code for each circuit to make it faster [3].
3. Look at the local truncation error (LTE) and choose the next time step. Integration is the trapezoidal rule by default, and second-order Gear and others can be chosen [3].

```mermaid
---
title: Fig. 5-1 One step of LTspice — every stage waits for the result of the previous one
---
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
    A["Build the nodal equations<br>of the whole circuit (MNA)"] --> B["LU-decompose the sparse matrix,<br>solve by forward and back substitution"]
    B --> C{"Has Newton's method<br>converged?"}
    C -->|not yet| B
    C -->|yes| D["Look at the truncation error<br>and choose the next step"]
    D -->|next step| A
```

### What does not suit an FPGA

| Point | Reason | How to break it down for real time |
| --- | --- | --- |
| Sparse LU decomposition | A long chain of sequential computation, each row waiting for the previous one. The shape of the matrix differs per circuit and is hard to lay out in parallel | Fix the time step for the linear part and compute the inverse (or LU) in advance. Every step is then only a matrix-vector product |
| The number of Newton iterations is not fixed | The number of iterations to converge changes with the voltages. An FPGA wants the clock count of one step fixed in advance | Fix the number of iterations (2 to 3). Accept the shortfall as error |
| Nonlinear devices change the matrix | The matrix values change with every Newton iteration, so it cannot be factored in advance | Compensation method: reduce the linear part to its equivalent circuit (Thevenin) seen from the nonlinear devices, and solve a small system of equations, one per device [6] |
| Variable time step | Real time wants output at a constant step | Fix the time step, fine enough for the fastest changes |

Broken down this way, it is no longer "the LTspice algorithm" but the fixed-step nodal method used in power electronics HIL.

### Estimating with the medium-wave AM radio

The circuit is [spice/superhet.cir](../spice/superhet.cir). There are 14 nets; adding the currents of the voltage sources and inductors gives about 20 unknowns.
The nonlinear devices are 2 transistors (2SC1815) and 1 diode.

Numbers checked here (the table in [02-wdf-vs-spice-results.en.md](02-wdf-vs-spice-results.en.md)):

| Time step | Difference from LTspice (out) | Relative to the 1.37 V audio swing |
| --- | --- | --- |
| 20 MHz (50 ns) | 74 mV | 5.4% |
| 40 MHz (25 ns) | 17 mV | 1.2% |
| 80 MHz (12.5 ns) | 3.5 mV | 0.26% |

```graph
# Graph (tommie-fence graph fence)
title: Fig. 5-2 Time step and difference from LTspice
lang: en
x: Sample rate Hz log 10M..100M
y: Difference from LTspice mV log 1..200
lines:
  AM radio output mV:
    - 20M 74
    - 40M 17
    - 80M 3.5
notes:
  - text above: Halving the step cuts the difference to about 1/4;\n1% needs 40 MHz or more
  - level 13.7
  - mark 40M
```

![Graph](out/graph/05-ltspice-algorithm-on-an-fpga.en.svg)

The horizontal level line is 1% (13.7 mV) of the 1.37 V audio swing.

- The difference comes from the coarseness of the trapezoidal rule's step; halving the step cuts it to about 1/4. Keeping it within 1% needs 40 MHz or more.
- These numbers leave out the transistor capacitances (Cje, Cjc) and transit time (Tf). With them included, the LTspice detector output changes to about 1/8.
  To reach the same accuracy with them included, the step is expected to become finer still.

Estimates per method (assuming a 200 MHz FPGA clock; not verified here):

| Method | What one step at 20 MHz needs | Does it fit the budget of one step (10 clocks)? |
| --- | --- | --- |
| LTspice as it is (sparse LU + Newton's method) | A 20-row LU decomposition for each Newton iteration. The latencies of floating-point operations chain for a few tens of stages | No. It needs hundreds of clocks |
| Fixed-step nodal method + compensation method | Linear part: a 20×20 matrix-vector product (about 5 stages of an adder tree). Nonlinear part: several Newton iterations of a small system for 5 junctions (2 transistors × 2 + diode), including exponentials | The linear part fits. The nonlinear part is tight even for one iteration |
| The wave method of this repository | 64 ticks per step. Real time needs 1.28 G ticks/s | Even at 1 tick per clock it is more than 6 times short |

Each step waits for the result of the previous step, so a deeper pipeline does not help. The waiting time (latency) is what decides.

### In the audio band it runs

At 48 kHz one sample is 20.8 µs, which gives about 4000 clocks at 200 MHz.

- Fixed-step nodal method: for a circuit with about 20 unknowns, it is expected to fit comfortably even with the compensation method and 3 Newton iterations.
- Wave method: even at 64 ticks, each tick can use 60 clocks. In the checks here, the common-emitter amplifier (2SC1815)
  differed from LTspice by 2.2 mV at 64 ticks.

### A realistic way to run an AM radio on an FPGA

```mermaid
---
title: Fig. 5-3 Split by stage — linear stages as IIR filters, only the nonlinear stages solved as devices
---
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
    ANT["Antenna tuning<br>L1, C1"] --> MIX["Mixer<br>Q1"] --> IF1["IF tuning<br>L2, C5"] --> AMP["IF amplifier<br>Q2"] --> IF2["IF tuning<br>L3, C7"] --> DET["Detector<br>D1"]
    classDef linear stroke-dasharray: 5 5
    class ANT,IF1,IF2 linear
```

Dashed boxes are linear stages (made into IIR filters); solid boxes are nonlinear stages (solved as devices).

1. **Split by stage.** The antenna tuning circuit (L1, C1) and the IF tuning circuits (L2, C5 and L3, C7) are linear,
   so make them fixed-step state-space equations (IIR filters). Even at 20 to 40 MHz they run on multiply-accumulates alone.
2. **Solve only the nonlinear stages as devices.** Reduce the transistors of the mixer and IF amplifier and the detector diode
   to a small system of equations by the compensation method, and fix the number of Newton iterations. Use a table for the exponential.
3. **Run only the part from the IF onward as a circuit.** Handle the antenna and mixing with formulas (DSP), and compute from the 455 kHz IF downstream as a circuit.
   A step of a few MHz is enough, but the distortion of the mixer is no longer reproduced.

## Survey of existing services

| Name | What it does | Real time | Relation to this note |
| --- | --- | --- | --- |
| SPICE² (Kapre, DeHon) [1] [2] | Parallelizes the SPICE device model evaluation and the sparse matrix solve on an FPGA | No | An example of putting the LTspice computation on an FPGA as it is. Overall 2.8 times a CPU on average (0.2 to 11 times). The matrix solve alone, 2.4 times on average [1] |
| OPAL-RT eHS [4] [5] | Solves power electronics circuits with a fixed-step nodal method on an FPGA | Yes | The minimum step is 32 ns (the value on the product page; 160 ns to 4 µs in documentation of an older version). A trick keeps the matrix unchanged by treating an open switch as a C and a closed one as an L. Amplification by transistors that bend continuously is out of scope |
| Dinavahi's lab (University of Alberta) [6] [7] | Solves nonlinear devices (IGBTs, magnetic saturation of transformers, etc.) by Newton's method on an FPGA | Yes | An example of the compensation method and Newton's method built in VHDL [6]. The targets are power systems and power electronics, with steps of the order of µs |
| WDF emulator on an FPGA (Alshaya et al.) | Puts a WDF tree on an FPGA | Yes (audio band) | Examined in [03-relation-to-sim-and-prior-work.en.md](03-relation-to-sim-and-prior-work.en.md) |

- No example of an FPGA solving MHz-band transistor circuits at device level in real time was found, as far as was searched.
- Power electronics HIL runs at steps of a few tens of ns because it treats switches as piecewise linear and avoids Newton's method.

## Differentiation / niche

- **Audio band:** the fixed-step nodal method also runs, so there is nothing that only the wave method can do.
  The advantage of the wave method is that there is no step that builds a matrix, and parts and nets can be laid out as the same small circuits
  ("Strengths and weaknesses" in [04-how-the-computation-works.en.md](04-how-the-computation-works.en.md)). The choice is made for ease of building, not for speed.
- **Medium-wave AM radio:** no method has room. Device-level real-time computation fits the budget with none of the LTspice style, the HIL style or the wave method.
  To "make an AM radio play on an FPGA", the mix that turns the linear stages into DSP comes first.

## References

1. [Kapre, SPICE²: A Spatial, Parallel Architecture for Accelerating the Spice Circuit Simulator (Caltech PhD thesis, 2010)](https://thesis.caltech.edu/6159/) — device model evaluation 6.5 times on average, matrix solve 2.4 times, overall 2.8 times. Only the abstract was read
2. [Kapre, DeHon, Parallelizing Sparse Matrix Solve for SPICE Circuit Simulation using FPGAs (FPT 2009)](https://ic.ese.upenn.edu/abstracts/matsolve_fpt2009.html) — the sparse matrix solve alone 1.2 to 64 times (geometric mean 8.8 times). Only the abstract was read
3. [Engelhardt, SPICE Differentiation (LT Journal)](https://www.analog.com/en/resources/technical-articles/spice-differentiation.html) — an explanation by the author of LTspice. The automatically generated sparse matrix solver, and the choice between the trapezoidal rule and Gear
4. [OPAL-RT, eHS solver](https://www.opal-rt.com/solver-ehs/) — product page. Minimum step 32 ns
5. [OPAL-RT, eHS Toolbox documentation (Main features)](https://opal-rt.atlassian.net/wiki/spaces/PFPET/pages/65672356/Main+features) — use of modified nodal analysis, range of time steps (older version)
6. Chen, Dinavahi, IEEE Trans. Ind. Electron. (2011) — a parallel solver of the compensation method and Newton's method (continuous and piecewise linear) built in VHDL.
   Known only from a search result summary. The title and the text are unconfirmed. The lab's papers are collected in the University of Alberta's institutional repository (ERA)
7. [Shi, MSc thesis (University of Alberta, 2016)](https://era.library.ualberta.ca/files/ct148fh390/Shi_Bo_201609_MSc.pdf) — one example of FPGA real-time computation from Dinavahi's lab. The content has not been read
