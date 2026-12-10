# Concerns and possible improvements of the wave method

English translation of [06-波の方式の懸念と改善案.md](06-波の方式の懸念と改善案.md). The Japanese note is the original.

Written: 2026-12-10 (addendum on 2026-12-11: results of notes 07 to 10)

A record of the weak points, concerns and possible improvements of this repository's method (parts and nets exchange waves, and ticks repeat until the waves settle).
The weak points are based on "Strengths and weaknesses" in [04-how-the-computation-works.en.md](04-how-the-computation-works.en.md) and the numbers measured in [02-wdf-vs-spice-results.en.md](02-wdf-vs-spice-results.en.md).
The concerns and possible improvements are estimates, and none has been tried yet.

Addendum (2026-12-11): since then, items 1 to 3 of "Order to try" were taken forward in [07-convergence-feedback-and-line-resistance.en.md](07-convergence-feedback-and-line-resistance.en.md).
The way to put it on an FPGA was decided in [10-fpga-with-rewritable-circuits.en.md](10-fpga-with-rewritable-circuits.en.md): "synthesize per circuit" (A).
The text and numbers as first written are kept, and what was learned is added as "Addendum". The current status is summarized in the next section.

## Current status (2026-12-11)

| Concern or weak point | Status | What was learned |
| --- | --- | --- |
| No guarantee of convergence | Partly solved | Linear circuits (voltage source, R, C, L) always converge for any positive line resistance (a proof outline, plus numbers for 6 circuits). The same argument holds for diodes. Transistors still have no guarantee (note 07) |
| Positive-feedback circuits not tried | Solved | A Schmitt trigger, an astable multivibrator and a Colpitts oscillator neither diverged nor ran away. More ticks bring them closer to the LTspice answer (note 07) |
| Transistors may break convergence | Partly solved | It did not break in the 5 circuits tried. But with a uniform line resistance of 500 Ω, saturating circuits need 256 ticks or more. Matching each pin to what it connects to gives 64 to 128 ticks (note 07) |
| The tick count varies widely with the shape of the circuit | Partly solved | For circuits without loops, choosing the line resistance from the circuit's shape needs only about "twice the depth" in ticks. A chain of 64 resistors goes from 13874 → 65 ticks, and a 10 Ω and 10 MΩ divider from 184 → 2 ticks. For circuits with loops (twin-T and others), even a numerical search gains only a factor of 2 (note 07) |
| Unusable at high frequencies | Unchanged | Even with only the stages after the IF, a Tang Nano 20K is 4 to 13 times short. A circuit with the IF lowered to 50 kHz falls within the estimate (note 08). The goal was narrowed to audio-band circuits (note 09) |
| A shortage of ticks cannot be detected | Not started | The watchdog circuit will be decided when the FPGA design starts |
| Resources on an FPGA | Not started | With synthesis per circuit (A, note 10), how GND and supply nets are handled can be decided per circuit (estimate). There is no integer computation for diodes and transistors yet |
| Fixed-point width may run short | Partly solved | Running the integer model for 1.28 M ticks, no rounding error accumulated in the waves that do not die out (0 LSB, note 07). Whether a 17-bit weight is enough for circuits with large value ratios is unconfirmed. With a different line resistance per pin, the part computation needs a multiplication |

Three big items remain.

1. **Computing diodes and transistors in integers** (the exponential, a fixed number of Newton iterations). The largest remaining work for building with A.
2. **A convergence guarantee for transistors, and how to choose the line resistance**. The best value moves with the operating point (saturation, cutoff).
3. **The tick count of circuits with loops**. A method corresponding to the R-type adaptor of WDF has not been looked into.

## Goal

- The reference model has shown that 11 circuits head to the same answer as LTspice. Before moving on to the FPGA design,
  list what is not known yet and what looks fixable, and decide what to check next.
- The comparison with putting the LTspice computation on an FPGA is in [05-ltspice-algorithm-on-an-fpga.en.md](05-ltspice-algorithm-on-an-fpga.en.md).

## Conclusion

The following is the conclusion as first written (2026-12-10). The later status is in "Current status" above.

- **The biggest concern is that there is no guarantee of convergence.** The circuits tried settled, but positive-feedback circuits and circuits with many transistors have not been tried.
- **Most weak points show up in the tick count.** The shape of the circuit (long series chains, large value ratios) and the choice of line resistance change the tick count by 10 times or more.
- **There are 9 possible improvements.** The 3 to start with are:
  1. Pin down convergence in theory (it decides whether this method holds up)
  2. Try positive-feedback circuits (same reason)
  3. Choose the line resistance automatically (expected to cut the tick count across the board)

## Weak points (known from measurement)

| Weak point | Numbers |
| --- | --- |
| Even linear circuits need iteration | 8 to 64 ticks per sample. SPICE solves a linear circuit in 1 pass |
| The tick count varies widely with the shape of the circuit | A resistor chain grows with roughly the square of its length (80 ticks for 4 resistors, 950 for 16, 13874 for 64). A 10 Ω and 10 MΩ divider takes 184 ticks |
| Too few ticks make the output lag | Running a chain of 4 resistors at 8 ticks leaves the output of the first sample 92 mV short. The voltage doubler was not enough at 32 ticks and needed 64 ticks |
| The best line resistance differs per circuit | The bridge circuit takes 10 ticks at 0.5 times the part's `R`, and 97 ticks at 0.1 times. The diode lines are fixed at 500 Ω |
| Fixed time step | 9.5 mV off at the corner where the diode starts to conduct (under 1 mV at 192 kHz) |
| Unusable at high frequencies | The medium-wave AM radio differs from LTspice by 5.4% even at 20 MHz and 64 ticks. Real time needs 1.28 G ticks/s |

```graph
# Graph (tommie-fence graph fence)
title: Fig. 6-1 Resistor chain and tick count
lang: en
x: Chain length resistors log 2..100
y: Settling time ticks log 1..100k
lines:
  Line resistance R / 2 ticks:
    - 4 80
    - 16 950
    - 64 13874
  5 × length squared ticks: 5*x^2
  From the shape (note 07) ticks:
    - 4 5
    - 16 17
    - 64 65
notes:
  - text above: Grew with roughly the square, but length + 1 when the line resistance is chosen from the shape
  - mark 16
```

![Graph](out/graph/06-concerns-and-improvements.en.svg)

## Concerns (not yet checked)

### No guarantee of convergence

Addendum (2026-12-11): linear circuits are now guaranteed. For diodes the argument holds (no rigorous proof written). Transistors still have no guarantee (note 07).

SIM, whose convergence has been proved, assumes the whole circuit is gathered into one junction and the port resistances are matched so that no reflection occurs
([03-relation-to-sim-and-prior-work.en.md](03-relation-to-sim-and-prior-work.en.md)). This method splits the junction per net and keeps reflections, so the proof does not apply as it stands.
All that can be said now is that "the 11 circuits tried settled".

### Positive-feedback circuits not tried

Addendum (2026-12-11): tried with 3 circuits, and all settled. It was the SPICE-style computation used for checking answers (`reference.py`) that stalled, on the Schmitt trigger and the astable multivibrator (note 07).

The local oscillator of the AM radio was given as a voltage source made from a formula (B source). For circuits whose loop gain exceeds 1, such as transistor oscillators, Schmitt triggers
and wideband op-amps, it is not known whether the tick iteration oscillates.

### Transistors may break convergence

Addendum (2026-12-11): it did not break in 5 circuits, adding the 3 positive-feedback circuits. But it is slow when the line resistance does not match (note 07).

A diode is a monotonic device whose current increases with voltage and which produces no energy, so it is expected to tend toward settling.
A transistor is a non-reciprocal device that drives current one way between its 3 pins, so this estimate may not hold.
Nothing has been checked other than the common-emitter amplifier and the medium-wave AM radio run at 64 ticks.

### A shortage of ticks cannot be detected while running

Addendum (2026-12-11): unchanged. To be decided when the FPGA design starts.

On an FPGA the tick count is fixed in advance. A nonlinear circuit settles at a speed that depends on the voltages,
so a count that is enough for the inputs tried may not be enough for another input. Right now, when it is short, nothing reports it; the output just lags.

### Resources on an FPGA

Addendum (2026-12-11): synthesis per circuit (A of note 10) was chosen, so only the multipliers and wiring the circuit needs are built.
A Tang Nano 20K has 48 multipliers, and with everything laid out, the IF stage of the medium-wave AM radio (which needs 60 to 70) does not fit (note 08).

- Power and GND nets have dozens of lines connected, and need that many more multipliers and wires.
- How to build the diode equation (Wright ω function) and the transistor's exponential in integers has not been decided yet.

### Fixed-point width may run short

Addendum (2026-12-11): it was confirmed that no rounding error accumulates in waves that do not die out (note 07). Whether 17 bits is enough for circuits with large value ratios has not been checked yet.

With a large value ratio such as 10 Ω and 10 MΩ, one of the net weights approaches 0.
The net weights are 17-bit unsigned fractions (the width that fits an 18 × 18-bit multiplier), and whether this width is enough has not been checked.

## Possible improvements (none verified at the time of writing)

Addendum (2026-12-11): the "Status" column was added.

| Idea | Where it helps | What it is | Status (2026-12-11) |
| --- | --- | --- | --- |
| Choose the line resistance automatically | Tick count, fixed line resistance | Per line, choose it from the `R` of the parts on both sides, or search offline for the value that minimizes the tick count. The line resistance changes only how fast the waves settle, not the answer, so it can be moved freely | Solved for circuits without loops (chosen from the shape). For circuits with loops, search gains only a factor of 2. For transistors, a rule that matches each pin to what it connects to (note 07) |
| Over-relaxation (SOR-like acceleration) | Number of iterations | The current iteration is close to the Jacobi method, computing parts and nets in turn. Multiplying the net voltage update by a factor ω of 1 to 2 may speed up convergence. Chebyshev acceleration is also a candidate | Not started |
| Gather slow shapes offline | Resistor chains, circuits with large value ratios | Gather series resistors and small clusters with large value ratios into one part (a small multi-port matrix) in advance. A mix that uses SIM or a WDF tree only locally | Probably no longer needed (resistor chains and dividers with large value ratios are solved by the choice of line resistance) |
| Start from a prediction of the next answer | Tick count per sample | Now it starts from the waves of the previous sample. Starting from waves extrapolated from the previous 2 samples may reduce the ticks | Not started |
| Watch settling in hardware | A shortage of ticks cannot be detected | Each sample, output the largest change of the waves in the last tick, and report when it exceeds a threshold. The tick count may also be varied within the budget | Not started |
| Pin down convergence in theory | No guarantee of convergence | With the argument that passive parts and scattering junctions do not increase energy, show that the error shrinks by a factor smaller than 1 every tick. The convergence condition of SIM [1] is a clue | Done for linear circuits. The argument holds for diodes. Not yet for transistors (note 07) |
| Try positive-feedback circuits | Positive feedback, transistors | See whether the tick iteration oscillates in a transistor oscillator, a Schmitt trigger and an op-amp voltage follower | Done (3 circuits; op-amp not yet) (note 07) |
| Treat GND and supply nets specially | Resources | For nets with a fixed potential, do not compute scattering, only reflection. Make nets with many lines connected into adder trees | Not started. To be decided with synthesis per circuit (A of note 10) |
| Refine only where the step is too coarse | Fixed time step | Instead of raising everything to 192 kHz, subdivide one sample finely only for the diode parts | Not started |

### Order to try

Addendum (2026-12-11): items 1 to 3 were done in note 07. The next step now is "What to do next" in note 10 (a tool that generates Verilog from a netlist, and integer computation for diodes and transistors).

1. **Pin down convergence in theory.** If the circuit shapes where it fails are known, the countermeasure is decided: avoid those shapes, or gather them.
2. **Try positive-feedback circuits.** It only means running the reference model, so the effort is small. If it oscillates, it is a counterexample to the theory of item 1.
3. **Choose the line resistance automatically.** The bridge circuit shows a 10-times difference, so if it works the gain is large.
4. The rest will be decided when the FPGA design starts (watchdog, handling of GND, fixed-point width).

## References

1. [Massi, Manino, Bernardini, DAFx24](https://pure.manchester.ac.uk/ws/portalfiles/portal/338508294/main_v5_camera_ready.pdf) — a restatement of SIM and its convergence condition. Read in [03-relation-to-sim-and-prior-work.en.md](03-relation-to-sim-and-prior-work.en.md)
2. [04-how-the-computation-works.en.md](04-how-the-computation-works.en.md) — tick count, line resistance, integer computation, strengths and weaknesses
3. [02-wdf-vs-spice-results.en.md](02-wdf-vs-spice-results.en.md) — differences from LTspice, and the judgment of practicality per circuit
4. [05-ltspice-algorithm-on-an-fpga.en.md](05-ltspice-algorithm-on-an-fpga.en.md) — comparison with the LTspice style and the fixed-step nodal method
5. [07-convergence-feedback-and-line-resistance.en.md](07-convergence-feedback-and-line-resistance.en.md) — the record of taking forward items 1 to 3 of "Order to try" in this note (addendum)
6. [08-only-the-stages-after-the-if-on-an-fpga.en.md](08-only-the-stages-after-the-if-on-an-fpga.en.md) — high-frequency circuits and the resources of the Tang Nano 20K (addendum)
7. [10-fpga-with-rewritable-circuits.en.md](10-fpga-with-rewritable-circuits.en.md) — how to put it on an FPGA. Decided on synthesis per circuit (A) (addendum)
