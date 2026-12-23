# wave-circuit-fpga: a real-time circuit emulator that connects parts by waves

[![ci](https://github.com/tommie-jp/wave-circuit-fpga/actions/workflows/ci.yml/badge.svg)](https://github.com/tommie-jp/wave-circuit-fpga/actions/workflows/ci.yml)

[English](README.md) | [日本語](README.ja.md)

![wave-circuit-fpga: every part of a circuit becomes a small simulator on an FPGA, and parts and nets exchange waves](docs/images/social-preview.png)

## Abstract

This project checks a method for running an electronic circuit on an FPGA in real time, by turning every part of the schematic into a small unit of computation.
Parts and nets (the points where parts meet) exchange only "waves" (one number that combines a voltage and a current) over their own lines. There is no equation (matrix) for the whole circuit anywhere.

A Python reference model was compared with LTspice on 11 circuits. All of them head to the same answer,
and 7 stay within 1% of the signal swing at 48 kHz and 32 ticks per sample (in one tick, every part and every net computes once).
On the FPGA (Tang Nano 20K), 7 linear circuits and 4 diode circuits matched the integer reference model bit for bit,
and all of them except a crystal radio ran at 48 kHz in real time.
There is no Verilog for transistor circuits yet, and high-frequency circuits such as a medium-wave AM radio are too slow to run in real time.

The figures are as of 2026-12-23. How to run the code is in [Appendix A](#appendix-a-reproducing-the-results).

## 1. Introduction

### 1.1 Goal

The goal is to generate Verilog source automatically from the schematic of an analogue circuit and to emulate that circuit in real time on an FPGA.
The aim is a device where you edit the schematic and that circuit runs in real time as drawn. The target is audio-band circuits.

This is a proof of concept (PoC) of the algorithm and has little practical use. If it has one, it is for education.

### 1.2 What exists and what does not

```mermaid
---
title: Fig. 1 From schematic to board. Dashed parts do not exist yet
---
%%{init: {"themeVariables": {"fontSize": "18px"}, "flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
    subgraph PC["Done on a PC"]
        S["Schematic of an analogue circuit"] -.->|read| N["Netlist<br>(part types, values, connections)"]
        N -->|generate| V["Verilog source<br>(one compute block<br>per part and per net)"]
        V -->|synthesise| W["Bitstream"]
    end
    REF["Python reference model"] -->|same computation| V
    W -->|program| P
    subgraph BOARD["FPGA (Tang Nano 20K)"]
        P["Parts and nets exchange waves and<br>compute one sample at a time"]
    end
    IN["Audio in"] -.-> P
    P -.-> OUT["Audio out"]
    classDef todo stroke-dasharray: 5 5
    class S,IN,OUT todo
```

On the PC, Verilog source is generated automatically from a table of parts and nets (the netlist).
The netlists are written in Python for now; nothing converts a schematic into one.
The parts that can become Verilog are those with two pins (voltage sources, resistors, capacitors, inductors and diodes), not transistors.
There is no audio input or output either: the input is made inside the FPGA and the output is read over JTAG.

### 1.3 Related methods

The waves and the trapezoidal rule are those of wave digital filters (WDF).
A textbook WDF rearranges the circuit into a tree of adaptors and computes it without iterating; this method keeps the connections as drawn and iterates until the waves settle.
The closest idea is the Scattering Iterative Method (SIM). SIM uses a scattering matrix for the whole circuit, while this method has only a junction per net
(SIM was checked in a later restatement [1]; the original paper was not available).
The iteration resembles the one in multidimensional WDF [2], and the structure resembles circuit simulation by the transmission-line method (TLM) [3].
WDF emulators on FPGAs exist with a tree structure [4]. No SIM on an FPGA was found in the search made.

When this repository says "WDF", it means this variant, not the textbook WDF.
The comparison is in [docs/03-relation-to-sim-and-prior-work.en.md](docs/03-relation-to-sim-and-prior-work.en.md).

## 2. Method

### 2.1 Splitting the circuit into parts and nets

Take a divider made of two resistors.

![Fig. 2 The example circuit (a two-resistor divider)](docs/out/circuit/00-readme-figures.en-1.svg)

The circuit is split into **parts** (boxes) and **nets** (circles, the points where parts meet). Parts and nets are joined by lines, and waves travel along the lines in both directions.

```mermaid
---
title: Fig. 3 The example circuit split into parts and nets
---
flowchart TB
    Vs["Part<br>Vs + Rs"] <-->|waves| n1(("Net<br>n1"))
    n1 <-->|waves| R0["Part<br>R0"]
    R0 <-->|waves| n2(("Net<br>n2"))
    n2 <-->|waves| RL["Part<br>RL"]
```

The other pins of Vs and RL go to ground, a net whose voltage is fixed at 0 V (left out of the diagram).

### 2.2 Ticks repeat until the waves settle

A part or a net looks only at the waves that arrive on its own lines and computes the waves it sends back. It sees nothing beyond its neighbours.
In **one tick**, every part computes once, then every net computes once.
Parts do not depend on each other, and neither do nets, so an FPGA can compute them at the same time.

After a few ticks, or a few tens, the waves settle, and the settled waves satisfy Kirchhoff's laws and the equation of every part at once.
Then the capacitors and inductors advance their state by one step. That is **one sample**, 20.8 µs at 48 kHz.

In the example circuit, the voltages are correct to six digits after 10 ticks. The equations and a worked example are in [docs/04-how-the-computation-works.en.md](docs/04-how-the-computation-works.en.md).

![Fig. 4 Node voltages settle within 10 ticks](docs/out/graph/00-readme-figures.en-1.svg)

### 2.3 Capacitors and inductors advance by the trapezoidal rule

The voltage of a capacitor is the integral of the current that flowed into it (`i = C·dv/dt`).
A digital computation advances time one sample (`Δt`) at a time, so the integral over one sample has to be approximated.
The **trapezoidal rule** joins the current at the start and at the end of the sample with a straight line and takes the area of the trapezoid under it as the integral.

```text
v[n] = v[n−1] + (Δt / 2C)·(i[n−1] + i[n])
     = s + R·i[n]        R = Δt / 2C,  s = v[n−1] + R·i[n−1]
```

`s` was fixed by the previous sample (the state), so for the length of one sample a capacitor behaves as a voltage source `s` in series with a resistance `R`.
An inductor (`v = L·di/dt`) takes the same form, with `R = 2L / Δt`.
For example, a 100 nF capacitor at 48 kHz (`Δt` = 20.8 µs) looks like a resistance of `R` = 104 Ω.

This way resistors, capacitors, inductors and sources are a voltage source and a resistance while the ticks repeat, and the computation needs only additions and multiplications.
Once the waves settle, the next state is made from the settled `v` and `i`: `s ← v + R·i`.

The trapezoidal rule is a standard method in SPICE too, and it is stable however coarse the step is. Halving `Δt` cuts the error to about a quarter.
In exchange, oscillations slow down slightly as their frequency approaches the sample rate (a 1.6 kHz oscillation at 48 kHz comes out 0.36% low).

### 2.4 The fixed-point model and the Verilog

There are two reference models: a double-precision floating-point one, and an integer one that computes in the same fixed point as the FPGA.
Waves in the integer model are signed 24-bit words (1 V = 2²⁰, up to ±8 V).
Resistors, capacitors, inductors and sources need only additions, subtractions and 2-bit shifts; a net needs one multiplication by a constant per line.
Diodes look up a table and interpolate linearly, and transistors run Newton's method inside one tick, up to 16 times.

The Verilog is written to match the integer model. The state registers of capacitors and inductors are 26 bits, 2 bits wider than a wave.
One tick is one clock (two for circuits with diodes, to read the table), and one more clock at the end of a sample stores the state.

### 2.5 Checking in three stages

Table 1 The three stages of checking

| Stage | Compared | Pass condition |
| --- | --- | --- |
| 1 | LTspice and the floating-point model | Within a tolerance (1 to 30 mV per circuit, 80 mV for the AM radio) |
| 2 | The floating-point model and the integer model | Within a tolerance |
| 3 | The integer model and the Verilog (simulator and board) | Not one bit different |

In addition, a reference solver that does not use waves and solves the equations of the whole circuit (the way SPICE does) is used only to check answers.
Only transient analysis is compared with LTspice, because transient analysis is all this method can do.
The board test also checks that deliberately broken circuits fail.

## 3. Results

### 3.1 All 11 circuits head to the same answer as LTspice

Below is a diode detector driven by a 1 kHz sine wave of 2 V amplitude. The outputs differ by at most 9.5 mV.

![Fig. 5 Diode detector](docs/out/circuit/00-readme-figures.en-2.svg)

![Fig. 6 Detector output matches LTspice within 9.5 mV](docs/out/graph/00-readme-figures.en-2.svg)

All 11 circuits tried (passive circuits, diodes, the 2SC1815 transistor) head to the same answer as LTspice (the voltage doubler at 64 ticks).
The reference solver, which uses the same trapezoidal rule, comes about four times closer to LTspice each time the step is halved.
What remains is therefore due to the coarse 48 kHz step, not to an error in the method.
Table 2 shows whether each circuit is usable in real time ([memo 02](docs/02-wdf-vs-spice-results.en.md)).

Table 2 Difference from LTspice at 48 kHz and 32 ticks

| Verdict | Circuits | Largest difference (of the signal swing) |
| --- | --- | --- |
| Under 1% (7 circuits) | Bridge, ringing bridge, diode detector, 3-stage RC ladder, chain of 4 resistors, diode clipper, common-emitter amplifier | 0.06 to 0.86% |
| Under 1% once the tick count or the sample rate is doubled (3 circuits) | 5th-order LC low-pass, twin-T notch, voltage doubler | 2.3%, 3.5% and 1.2% |
| Cannot run in real time (1 circuit) | Medium-wave AM radio (computed at 20 MHz and 64 ticks) | 5.4% |

### 3.2 Linear circuits always converge, and the shape of the circuit sets the tick count

Linear circuits (voltage source, R, C, L) converge for any positive line resistance,
because parts never add power to the waves and nets conserve it (a proof outline is written, and 6 circuits were checked numerically).
The same argument holds for diodes (no rigorous proof is written). Transistors amplify, so there is no guarantee for them.
Three positive-feedback circuits (a Schmitt trigger, an astable multivibrator and a Colpitts oscillator) did not diverge, and approached the LTspice answer with more ticks
([memo 07](docs/07-convergence-feedback-and-line-resistance.en.md)).

The shape of the circuit, more than the number of parts, sets the tick count.
A bridge needs only 10 to 20 ticks, but series connections are slow:
a series capacitor with a 1 kHz corner took 131 ticks to settle to 24-bit precision, and two took 471 ([memo 13](docs/13-test-plan-from-single-parts-to-the-am-radio.en.md)).

Two ways to cut the tick count were tried. Both results are from the floating-point model only and are not in the Verilog.
For circuits without loops, choosing the line resistance from the shape of the circuit cuts the count sharply: a chain of 64 resistors went from 13874 ticks to 65 ([memo 07](docs/07-convergence-feedback-and-line-resistance.en.md)).
Constants that each part decides from its own information helped in 3 of 8 circuits ([memo 11](docs/11-fewer-ticks-with-per-part-rules.en.md)).

### 3.3 Integer arithmetic stays close to floating point

For linear parts, 24-bit words, 18-bit coefficients and 16 ticks give an SNR of 91 to 102 dB (`experiments.fixed_point`).
With a diode table of 15.6 mV steps, the integer model stays within 0.073 mV of the floating-point model in 8 circuits run with enough ticks.
The voltage doubler was off by 1.05 mV; the cause is the width of the net coefficients, not the diode.
For transistors, with up to 16 Newton iterations, the difference from the reference solver goes down to 3 µV for an emitter follower and 0.2 mV for a common-emitter amplifier.
With only one iteration per tick, the astable multivibrator does not oscillate (memo 13; the English translation does not yet include these results, see the [Japanese original](docs/13-部品1個から中波ラジオまでのテストの方針.md)).

### 3.4 The 11 circuits on the board match the integer model bit for bit

The Verilog generated from a netlist matched the integer model both in a simulator (iverilog) and on the board (Tang Nano 20K).
These are not the same 11 circuits as in 3.1: the board set includes small circuits such as two resistors, and the crystal radio, but no transistor circuit.
On the board, at 32 ticks, the CRC of 48,000 outputs (1 s) was compared, and the first 1024 outputs one by one (the crystal radio's CRC covers 20,000).

Table 3 Circuits that passed on the board ([memo 12, in Japanese](docs/12-実機のリアルタイム動作をJTAGで確かめる方法.md))

| Circuits | Count | How they run | Clocks per sample | LUT4 | MULT18X18 |
| --- | --- | --- | --- | --- | --- |
| Linear (series and shunt resistor, series C, series L, bridge, 5th-order LC low-pass, twin-T) | 7 | Real time, 48 kHz | 34 | 1864 to 3702 | 3 to 12 |
| Diode (detector, clipper, voltage doubler) | 3 | Real time, 48 kHz | 66 | 2325 to 2969 | 6 to 10 |
| Crystal radio | 1 | 375 kHz (1/53 of real time) | 66 | 3119 | 9 |

LUT4 and MULT18X18 are as reported by nextpnr and include the measuring circuit and the JTAG port (the chip has 20736 LUT4 and 48 MULT18X18 in total).
The clock is 27 MHz, so one 48 kHz sample has 562 to 563 clocks.
The crystal radio samples at 20 MHz, so it ran slowed down and only its answers were compared.

The test was also checked to catch errors.
Circuits with a deliberately broken net coefficient, tick count, sample-strobe divider or diode table all failed.

## 4. Discussion

### 4.1 Audio circuits have speed to spare; multipliers run out first

An audio circuit needs 48 kHz × 32 ticks = 1.54 M ticks/s.
As Table 3 shows, of the 562 clocks in a sample a linear circuit uses 34 (about 6%) and a diode circuit 66 (about 12%).

The size of the circuit hits a limit in the multipliers.
The present design, which lays out every part and net side by side, fits about 24 non-ground pins.
A common-emitter amplifier (16 pins) fits; the medium-wave AM radio (45 pins) does not.
The multiplications inside diodes and transistors are not in this count (see the [Japanese memo 04](docs/04-計算方法.md)).

### 4.2 It suits a device that loads many audio-band circuits

It suits running audio-band analogue circuits (effects, amplifiers, filters) with the connections as drawn.
Changing a part value, breaking a part or rewiring the circuit is an edit to the circuit.
To build one effect pedal, a real circuit or a DSP is enough, so the method pays off as a general device that loads many circuits (teaching, prototyping).

It does not suit high-frequency circuits.
For a medium-wave AM radio the computation is correct, but real time needs 1.28 G ticks/s, and still 320 M ticks/s when only the stages after the 455 kHz IF are kept
([memo 08](docs/08-only-the-stages-after-the-if-on-an-fpga.en.md)).
If the goal is to receive and demodulate radio, an ordinary SDR is lighter and performs better ([memo 09](docs/09-strengths-and-weaknesses-vs-sdr.en.md)).

### 4.3 Passing on the board shows only that the computation equals the integer model

An output whose waves have not settled for lack of ticks still matches the integer model run with the same tick count.
The diode detector is such a case: its output changes slightly with more ticks, so it has not fully settled at 32 ([memo 12, in Japanese](docs/12-実機のリアルタイム動作をJTAGで確かめる方法.md)).
Whether the answer is right as a circuit is checked in stages 1 and 2, so the tick count is decided in Python first.

## 5. Limitations and open problems

- Verilog for transistors, and running them on the board. The integer model exists, but how to run up to 16 Newton iterations per tick on an FPGA is undecided
- Conversion from a schematic (tommie-fence YAML) to a netlist
- Input and output outside the board (a DAC, audio)
- Word width. Waves reach ±8 V only, so transistor circuits with a 9 V supply do not fit as they are
- A convergence guarantee for circuits with transistors
- A way to choose the line resistance from the circuit's shape when the circuit has loops
- Transistor capacitances and transit time. Without them the model does not match a real part at high frequency
- Only a 27 MHz clock has been checked on the board
- Apart from the circuits run on the board, every FPGA speed and resource figure is an estimate

## 6. Conclusion

A method with no matrix, in which parts and nets exchange waves, headed to the same answer as LTspice on the 11 circuits tried.
Circuits of two-pin parts also run on the FPGA without one bit of difference from the integer model, with speed to spare in the audio band.

What is missing for the goal, a circuit that runs in real time as soon as the schematic is edited, is Verilog for transistors, conversion from a schematic to a netlist, and audio input and output.
Larger circuits will also need a different use of the multipliers.

## References

1. Proverbio, Bernardini and Sarti, EUSIPCO 2020 ([PDF](https://www.eurasip.org/Proceedings/Eusipco/Eusipco2020/pdfs/0000151.pdf)): a restatement of SIM, and a way to reduce updates of the scattering matrix
2. Schwerdtfeger and Kummert, EUSIPCO 2014 ([PDF](https://new.eurasip.org/Proceedings/Eusipco/Eusipco2014/HTML/papers/1569923213.pdf)): iteration in multidimensional WDF
3. Hui and Christopoulos, Proc. IEE A, vol. 139, no. 6, 1992 ([abstract](https://repository.hku.hk/handle/10722/136928)): circuit simulation by TLM
4. Alshaya et al., ISCAS 2016 ([abstract](https://ieeexplore.ieee.org/document/7527483)): a WDF emulator on an FPGA

## Appendix A. Reproducing the results

Python 3.11 or later is required. LTspice is not: the waveforms to compare against are in `data/ltspice/`.

```bash
python3 -m venv .venv
.venv/bin/pip install numpy pytest pytest-xdist
.venv/bin/python -m pytest -n auto --dist worksteal  # all tests, about 1 min on 4 cores
.venv/bin/python -m experiments.compare_ltspice      # comparison with LTspice (behind Table 2)
```

The Verilog tests need iverilog (they are skipped without it).
The board test needs a Tang Nano 20K, the OSS CAD Suite, and a working tree of
[tommie-circuit-workbook](https://github.com/tommie-jp/tommie-circuit-workbook), which holds the JTAG port and the build tools.

```bash
export TOMMIE_CIRCUIT_WORKBOOK=<working tree of tommie-circuit-workbook>
.venv/bin/python -m hwtest.run bridge                # on the board; exit code 0 if it passes
.venv/bin/python -m hwtest.run bridge --broken coef  # a deliberately broken circuit; fails (1)
.venv/bin/python -m hwtest.run bridge --sim          # without the board (simulation)
```

The scripts in `experiments/` print the numbers in the tables of the notes.

| Command (after `.venv/bin/python -m`) | Prints |
| --- | --- |
| `experiments.compare_ltspice` | The difference from LTspice for each circuit |
| `experiments.finer_steps` | The difference from LTspice with finer time steps |
| `experiments.tick_count` | The ticks each circuit needs |
| `experiments.fixed_point` | Fixed-point accuracy |
| `experiments.fixed_transistor` | Accuracy of the integer transistor (about 3 min) |
| `experiments.convergence_theory` | A numerical check of the convergence theory |
| `experiments.link_resistance` | How the line resistance is chosen, and the tick counts |
| `experiments.part_rules` | Per-part constants and the tick counts (about 15 min) |
| `experiments.feedback_circuits` | The three positive-feedback circuits (about 10 min) |
| `experiments.if_stage`, `experiments.if_50khz` | The stages of the AM radio after the IF (about 2.5 min each) |
| `experiments.rtl_resources` | Resources and maximum frequency of the Verilog (needs the OSS CAD Suite) |

Redrawing the schematics and graphs in `docs/` needs Node.js 22 or later.

```bash
npm install                            # install the drawing tools (tommie-fence), once
.venv/bin/python -m scripts.figures    # redraw the fences in docs/ as SVG
```

## Appendix B. Layout

| Path | Role |
| --- | --- |
| `wavesim/` | The reference model: `float_sim.py` (floating point), `fixed_sim.py` (bit-accurate integers), `reference.py` (a SPICE-style solver used only to check answers), `verilog.py` (generates Verilog from a netlist) |
| `rtl/` | Verilog for parts and nets, and the measuring circuit for the board |
| `hwtest/` | Tests on the board and in simulation: expected values and the verdict |
| `tests/` | Tests that reproduce the numbers in the notes, and tests of the Verilog |
| `experiments/` | Scripts that print the tables in the notes |
| `spice/` | The netlists given to LTspice |
| `data/ltspice/` | The waveforms LTspice produced (CSV) |
| `docs/` | Design notes in Japanese, with English translations (`*.en.md`). `docs/out/` holds the figures as SVG |
| `scripts/figures.py` | Draws the schematics and graphs in `docs/` as SVG |

## Appendix C. Figures

The schematics and graphs in this README and in the notes under `docs/` are drawn with [tommie-fence](https://github.com/tommie-jp/tommie-fence):
[circuit-fence](https://github.com/tommie-jp/tommie-fence/tree/main/packages/circuit-fence) for the schematics and [graph-fence](https://github.com/tommie-jp/tommie-fence/tree/main/packages/graph-fence) for the graphs.
Both are written inside the Markdown as YAML fences (` ```circuit `, ` ```graph `), so the parts, connections and data are kept as text.
Block and sequence diagrams are PlantUML fences (` ```plantuml `).

GitHub does not render the fences, so `scripts/figures.py` draws each one as SVG (`docs/out/`) and puts an image line right after it.
The comment on the first line of each fence (such as `# Schematic (tommie-fence circuit fence)`) is a label saying what the figure is.
The script writes the image lines and the labels, so to change a figure, edit only the fence and run `scripts.figures`.
With the tommie-fence extension in VS Code (the `.vsix` on the [releases page](https://github.com/tommie-jp/tommie-fence/releases)), the Markdown preview shows the fences as figures.
To try the fences without installing anything, use the [playground](https://tommie-jp.github.io/tommie-fence/), which runs in the browser.

## Appendix D. Design notes

Each note starts with its conclusion. The notes were written in Japanese; the links below go to the English translations, and each translation links to its Japanese original.

| Note | Contents | Original |
| --- | --- | --- |
| [01 Test circuits](docs/01-test-circuits.en.md) | Schematics and inputs of the circuits used for checking | [Japanese](docs/01-検証に使った回路.md) |
| [02 WDF and SPICE simulation results](docs/02-wdf-vs-spice-results.en.md) | Waveforms of 11 circuits overlaid on LTspice | [Japanese](docs/02-WDFとSPICEのシミュレーション結果.md) |
| [03 Relation to SIM and other prior work](docs/03-relation-to-sim-and-prior-work.en.md) | How the method differs from SIM, WDF and TLM | [Japanese](docs/03-SIMなど先行研究との関係.md) |
| [04 How the computation works](docs/04-how-the-computation-works.en.md) | Equations, a worked example, strengths and weaknesses | [Japanese](docs/04-計算方法.md) |
| [05 Can the LTspice algorithm run in real time on an FPGA?](docs/05-ltspice-algorithm-on-an-fpga.en.md) | Comparison with putting SPICE itself on an FPGA | [Japanese](docs/05-LTspiceの計算方法をFPGAで実時間に回せるか.md) |
| [06 Concerns and possible improvements](docs/06-concerns-and-improvements.en.md) | Weak points and what to check next | [Japanese](docs/06-波の方式の懸念と改善案.md) |
| [07 Convergence theory, positive feedback, line resistance](docs/07-convergence-feedback-and-line-resistance.en.md) | Proof outline, three positive-feedback circuits, choosing the line resistance | [Japanese](docs/07-収束の理論と正帰還の回路と線の抵抗.md) |
| [08 Running only the stages after the IF on an FPGA](docs/08-only-the-stages-after-the-if-on-an-fpga.en.md) | The tick rate needed for the back half of an AM radio | [Japanese](docs/08-IFから後ろだけをFPGAで回す案の検討.md) |
| [09 Strengths and weaknesses against an ordinary SDR](docs/09-strengths-and-weaknesses-vs-sdr.en.md) | What this method should be used for | [Japanese](docs/09-普通のSDRと比べたWDFの長所と短所.md) |
| [10 Building an FPGA whose circuit can be rewritten](docs/10-fpga-with-rewritable-circuits.en.md) | Ways to change the circuit without synthesizing again | [Japanese](docs/10-回路を書き換えられるFPGAの作り方の検討.md) |
| [11 Fewer ticks with per-part rules](docs/11-fewer-ticks-with-per-part-rules.en.md) | Constants each part decides from its own information, and the ticks in 8 circuits | [Japanese](docs/11-部品ごとの計算方法でtickを減らす.md) |
| [12 Checking real-time operation on the board over JTAG](docs/12-checking-real-time-operation-over-jtag.en.md) | How to check over JTAG, with no external circuit, that the engine runs in real time, and automated tests (linear and diode circuits checked on the board; the Japanese memo has the results) | [Japanese](docs/12-実機のリアルタイム動作をJTAGで確かめる方法.md) |
| [13 Test plan: from single parts to the medium-wave AM radio](docs/13-test-plan-from-single-parts-to-the-am-radio.en.md) | The order of stages starting from virtual VNA tests of one part, and how LTspice, the models and the FPGA are compared (a plan; linear and diode circuits have been compared with the FPGA, the Japanese memo has the results) | [Japanese](docs/13-部品1個から中波ラジオまでのテストの方針.md) |
| [14 Checking the circuits by ear and by numbers with sound over USB](docs/14-USBで音を通して回路を確かめる.md) (Japanese) | Sending the sound of a PC through a circuit on the FPGA to its speaker; seven circuits compared with the model, their frequency responses and waveforms | [Japanese](docs/14-USBで音を通して回路を確かめる.md) |
| [16 Receiving JJY and sending the time over UART](docs/16-receiving-jjy-time-over-uart.en.md) | A concept for reading the time from the 40 kHz Japanese standard-time signal with a diode detector circuit (arithmetic and simulation only; not built yet) | [Japanese](docs/16-標準電波JJYを受けて時刻をUARTに出す構想.md) |

## License

MIT ([LICENSE](LICENSE))

LTspice is a trademark of Analog Devices, Inc. Tang Nano is a product of Sipeed.
