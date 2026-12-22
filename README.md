# wave-circuit-fpga

[![ci](https://github.com/tommie-jp/wave-circuit-fpga/actions/workflows/ci.yml/badge.svg)](https://github.com/tommie-jp/wave-circuit-fpga/actions/workflows/ci.yml)

[English](README.md) | [日本語](README.ja.md)

![wave-circuit-fpga: every part of a circuit becomes a small simulator on an FPGA, and parts and nets exchange waves](docs/images/social-preview.png)

A circuit emulator that runs an electronic circuit on an FPGA in real time, by turning every part of the schematic into a small unit of computation.
The parts only exchange "waves" (one number that combines a voltage and a current). There is no equation (matrix) for the whole circuit anywhere.

## Goal

Generate Verilog source automatically from the schematic of an analogue circuit, and emulate that circuit in real time on an FPGA (Tang Nano 20K).
The aim is a device where you edit the schematic and that circuit runs in real time as drawn. The target is audio-band circuits.

```mermaid
%%{init: {"themeVariables": {"fontSize": "18px"}, "flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
    subgraph PC["Done on a PC"]
        S["Schematic of an analogue circuit"] -->|read| N["Netlist<br>(part types, values, connections)"]
        N -->|generate| V["Verilog source<br>(one compute block<br>per part and per net)"]
        V -->|synthesise| W["Bitstream"]
    end
    REF["Python reference model<br>(exists now)"] -.->|same computation| V
    W -->|program| P
    subgraph BOARD["FPGA (Tang Nano 20K)"]
        P["Parts and nets exchange waves and<br>compute one sample at a time"]
    end
    IN["Audio in"] --> P --> OUT["Audio out"]
    classDef todo stroke-dasharray: 5 5
    class S,N,V,W,P todo
```

- Dashed boxes are not built yet. Solid boxes exist now.
- On the PC, the schematic becomes a table of parts and nets (the netlist), and the Verilog source is generated from that table.
- Inside the FPGA, every part and every net becomes a small compute block, and they all run at the same time. How they compute is explained in the next section, How it works.
- What exists now is the Python reference model, which does the same computation the FPGA will do, and the Verilog for circuits of two-pin parts (voltage sources, resistors, capacitors, inductors and diodes). The Verilog is written to match the model.

> **Status:** the Python reference model that checks the method mostly works.
> All 11 circuits tried head to the same answer as LTspice, and 7 of them stay within 1% of the signal swing at 48 kHz and 32 ticks
> ([What has been checked](#what-has-been-checked)).
> The tool that generates Verilog from a netlist handles voltage sources, resistors, capacitors, inductors and diodes so far (checked to match the integer reference model bit for bit, both in a simulator and on a Tang Nano 20K, where they run at 48 kHz and are read over JTAG; a crystal radio, which samples at 20 MHz, runs slowed down and only its answers are compared; see [memo 12, in Japanese](docs/12-実機のリアルタイム動作をJTAGで確かめる方法.md)). Transistors are not done yet.

## Purpose

This is a proof of concept (PoC) of the algorithm. It has little practical use.
If it has one, it is for education.

## How it works

Take a divider made of two resistors.

![Fig. 1 The example circuit (a two-resistor divider)](docs/out/circuit/00-readme-figures.en-1.svg)

The circuit is split into **parts** (boxes) and **nets** (circles, the points where parts meet).
Parts and nets are joined by lines, and waves travel along the lines in both directions.

```mermaid
flowchart TB
    Vs["Part<br>Vs + Rs"] <-->|waves| n1(("Net<br>n1"))
    n1 <-->|waves| R0["Part<br>R0"]
    R0 <-->|waves| n2(("Net<br>n2"))
    n2 <-->|waves| RL["Part<br>RL"]
```

(The other pins of Vs and RL go to ground, a net whose voltage is fixed at 0 V. It is left out of the diagram.)

- A part or a net looks only at the waves that arrive on its own lines and computes the waves it sends back. It sees nothing beyond its neighbours.
- In **one tick**, every part computes once, then every net computes once. They do not depend on each other, so an FPGA can compute all of them at the same time.
- After a few ticks, or a few tens, the waves settle. The settled waves satisfy Kirchhoff's laws and the equation of every part at once.
- Then the capacitors and inductors advance their state by one step. That is **one sample** (20.8 µs at 48 kHz).

In the example circuit, the voltages are correct to six digits after 10 ticks.

![Fig. 2 Node voltages settle within 10 ticks](docs/out/graph/00-readme-figures.en-1.svg)

The equations and a worked example are in [docs/04-how-the-computation-works.en.md](docs/04-how-the-computation-works.en.md).

### Capacitors and inductors advance by the trapezoidal rule

The voltage of a capacitor is the integral of the current that flowed into it (`i = C·dv/dt`).
A digital computation advances time one sample (`Δt`) at a time, so the integral over one sample has to be approximated.
The **trapezoidal rule** joins the current at the start and at the end of the sample with a straight line and takes the area of the trapezoid under it as the integral.

```text
v[n] = v[n−1] + (Δt / 2C)·(i[n−1] + i[n])
     = s + R·i[n]        R = Δt / 2C,  s = v[n−1] + R·i[n−1]
```

`s` was fixed by the previous sample (the state). So for the length of one sample, a capacitor behaves as a voltage source `s` in series with a resistance `R`.
An inductor (`v = L·di/dt`) takes the same form, with `R = 2L / Δt`.
For example, a 100 nF capacitor at 48 kHz (`Δt` = 20.8 µs) looks like a resistance of `R` = 104 Ω.

- This way every part is a voltage source and a resistance while the ticks repeat, and the computation needs only additions and multiplications.
- Once the waves settle, the next state is made from the settled `v` and `i`: `s ← v + R·i`. This is what "advance their state by one step" means.
- The trapezoidal rule is a standard method in SPICE too, and it is stable however coarse the step is. Halving `Δt` cuts the error to about a quarter.
- In exchange, oscillations slow down slightly as their frequency approaches the sample rate (a 1.6 kHz oscillation at 48 kHz comes out 0.36% low).

The method uses the same waves and trapezoidal rule as wave digital filters (WDF). Unlike a textbook WDF, it does not rearrange the circuit into a tree; it iterates until the waves settle.
When the notes say "WDF", they mean this variant (how it relates to existing methods is in [docs/03-relation-to-sim-and-prior-work.en.md](docs/03-relation-to-sim-and-prior-work.en.md)).

## What has been checked

The waveforms of the reference model are compared with LTspice running the same circuit. Below is a diode detector driven by a 1 kHz sine wave of 2 V amplitude.

![Fig. 3 Diode detector](docs/out/circuit/00-readme-figures.en-2.svg)

![Fig. 4 Detector output matches LTspice within 9.5 mV](docs/out/graph/00-readme-figures.en-2.svg)

| Question | Result | Note |
| --- | --- | --- |
| Does it give the same answer as LTspice? | All 11 circuits tried (passive circuits, diodes, the 2SC1815 transistor) head to the same answer. The difference comes from the coarse 48 kHz time step | [02](docs/02-wdf-vs-spice-results.en.md) |
| Is it usable in the audio band? | At 48 kHz and 32 ticks, 7 circuits stay within 1% of the signal swing from LTspice. 3 more do so once the tick count or the sample rate is doubled | [02](docs/02-wdf-vs-spice-results.en.md) |
| Does it always converge? | Linear circuits (voltage source, R, C, L) always converge (a proof outline, plus numbers for 6 circuits). The same argument holds for diodes. There is no guarantee for transistors | [07](docs/07-convergence-feedback-and-line-resistance.en.md) |
| Does positive feedback make it run away? | A Schmitt trigger, an astable multivibrator and a Colpitts oscillator did not diverge, and approached the LTspice answer | [07](docs/07-convergence-feedback-and-line-resistance.en.md) |
| How many ticks does it need? | The shape of the circuit decides, not the number of parts. A bridge needs 10 to 20 ticks. For circuits without loops, a better choice of line resistance cuts the count sharply (a chain of 64 resistors: 13874 ticks → 65 ticks) | [04](docs/04-how-the-computation-works.en.md), [07](docs/07-convergence-feedback-and-line-resistance.en.md) |
| Does it work in integers? | With 24-bit words, 18-bit coefficients and 16 ticks, the SNR is 91 to 102 dB (linear parts only) | `experiments.fixed_point` |
| Is an FPGA fast enough? | An audio circuit needs 48 kHz × 32 ticks = 1.54 M ticks/s. That is within the estimate for a Tang Nano 20K (25 to 75 M ticks/s). Seven linear circuits and three diode circuits have run 48 kHz × 32 ticks on the board | [08](docs/08-only-the-stages-after-the-if-on-an-fpga.en.md), [09](docs/09-strengths-and-weaknesses-vs-sdr.en.md) |

## What it suits, and what it does not

- **Suits:** running audio-band analog circuits (effects, amplifiers, filters) straight from the schematic. Changing a part value, breaking a part or rewiring the circuit is an edit to the schematic.
- **Does not suit:** high-frequency circuits. For a medium-wave AM radio the computation is correct, but real time needs 1.28 G ticks/s, and still 320 M ticks/s when only the stages after the 455 kHz IF are kept.
- **Does not suit:** receiving and demodulating radio as the goal. An ordinary SDR is lighter and performs better.
- To build one effect pedal, a real circuit or a DSP is enough. This method pays off as a general device that loads many circuits (teaching, prototyping).

## Run

Python 3.11 or later is required. LTspice is not: the waveforms to compare against are in `data/ltspice/`.

```bash
python3 -m venv .venv
.venv/bin/pip install numpy pytest
.venv/bin/python -m pytest                        # 145 tests, about 105 s
.venv/bin/python -m experiments.compare_ltspice   # print the comparison with LTspice
```

The scripts in `experiments/` print the numbers in the tables of the notes.

| Command (after `.venv/bin/python -m`) | Prints |
| --- | --- |
| `experiments.compare_ltspice` | The difference from LTspice for each circuit |
| `experiments.finer_steps` | The difference from LTspice with finer time steps |
| `experiments.tick_count` | The ticks each circuit needs |
| `experiments.fixed_point` | Fixed-point accuracy |
| `experiments.convergence_theory` | A numerical check of the convergence theory |
| `experiments.link_resistance` | How the line resistance is chosen, and the tick counts |
| `experiments.feedback_circuits` | The three positive-feedback circuits (about 10 min) |
| `experiments.if_stage`, `experiments.if_50khz` | The stages of the AM radio after the IF (about 2.5 min each) |

Redrawing the schematics and graphs in `docs/` needs Node.js 22 or later.

```bash
npm install                            # install the drawing tools (tommie-fence), once
.venv/bin/python -m scripts.figures    # redraw the fences in docs/ as SVG
```

## Layout

| Path | Role |
| --- | --- |
| `wavesim/` | The reference model: `float_sim.py` (floating point), `fixed_sim.py` (bit-accurate integers, linear parts only), `reference.py` (a SPICE-style solver used only to check answers) |
| `tests/` | Tests that reproduce the numbers in the notes |
| `experiments/` | Scripts that print the tables in the notes |
| `spice/` | The netlists given to LTspice |
| `data/ltspice/` | The waveforms LTspice produced (CSV) |
| `docs/` | Design notes in Japanese, with English translations (`*.en.md`). `docs/out/` holds the figures as SVG |
| `scripts/figures.py` | Draws the schematics and graphs in `docs/` as SVG |

## Figures

The schematics and graphs in this README and in the notes under `docs/` are drawn with [tommie-fence](https://github.com/tommie-jp/tommie-fence):
[circuit-fence](https://github.com/tommie-jp/tommie-fence/tree/main/packages/circuit-fence) for the schematics and [graph-fence](https://github.com/tommie-jp/tommie-fence/tree/main/packages/graph-fence) for the graphs.
Both are written inside the Markdown as YAML fences (` ```circuit `, ` ```graph `), so the parts, connections and data are kept as text.

GitHub does not render the fences, so `scripts/figures.py` draws each one as SVG (`docs/out/`) and puts an image line right after it.
The comment on the first line of each fence (such as `# Schematic (tommie-fence circuit fence)`) is a label saying what the figure is.
The script writes the image lines and the labels, so to change a figure, edit only the fence and run `scripts.figures`.
With the tommie-fence extension in VS Code (the `.vsix` on the [releases page](https://github.com/tommie-jp/tommie-fence/releases)), the Markdown preview shows the fences as figures.
To try the fences without installing anything, use the [playground](https://tommie-jp.github.io/tommie-fence/), which runs in the browser.

## Design notes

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
| [13 Test plan: from single parts to the medium-wave AM radio](docs/13-test-plan-from-single-parts-to-the-am-radio.en.md) | The order of stages starting from virtual VNA tests of one part, and how LTspice, the models and the FPGA are compared (a plan, not tried on an FPGA) | [Japanese](docs/13-部品1個から中波ラジオまでのテストの方針.md) |

## Not done yet

- Verilog for transistors, and running them on hardware. Apart from the synthesis and board results of linear and diode circuits (memos [04](docs/04-計算方法.md) and [12](docs/12-実機のリアルタイム動作をJTAGで確かめる方法.md), in Japanese), every FPGA speed and resource figure here is an estimate
- A convergence guarantee for circuits with transistors
- A way to choose the line resistance from the circuit's shape when the circuit has loops
- Transistor capacitances and transit time (at high frequency the model does not match a real part)
- Conversion from a schematic (tommie-fence YAML) to a netlist

## License

MIT ([LICENSE](LICENSE))

LTspice is a trademark of Analog Devices, Inc. Tang Nano is a product of Sipeed.
