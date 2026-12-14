# Fewer ticks with per-part rules

English translation of [11-部品ごとの計算方法でtickを減らす.md](11-部品ごとの計算方法でtickを減らす.md). The Japanese note is the original.

Written: 2026-12-14

This note checks whether the number of ticks one sample needs can be cut by giving each kind of part its own way of computing.
In this method, parts and nets look only at their own lines. So ideas that look at the whole circuit (merging parts, choosing line resistances from the circuit's shape) are not used.
Only **rules that a part decides from the information on its own pins** are allowed. Every part of the same kind uses the same constants in every circuit.

## Conclusion

- **With the constants below for sources, capacitors, diodes and transistors, 3 of the 8 circuits need fewer ticks and the rest need the same.** No circuit needs more, and none diverged.
- The ones that improved are the antenna (8 → 6), the common-emitter amplifier (32 → 20) and the diode detector (12 → 10).
- **The IF stage (48) and the voltage doubler (96) did not improve.** Their slowest part of the error shrinks only to 0.71 to 0.91 times per tick, and that is not something a part can fix from its own information (see "Circuits that did not improve" below).
- In the reference model, use `simulate(..., part_rules=TUNED_PART_RULES)`. Without it, the computation is the same as before.

| Part | Predict | Relax | Momentum |
| --- | --- | --- | --- |
| Source (V) | 0.5 | 1 (as is) | 0 |
| Capacitor (C) | 0.5 | 1 | 0 |
| Diode (D) | 0.5 | 0.85 | 0.2 |
| Transistor (Q) | 0.5 | 1 | 0.2 |
| Resistor (R), inductor (L) | 0 | 1 | 0 |

- **Predict**: at the start of a sample, move this share of the change between the waves at the end of the last two samples further before starting (0 starts from where the last sample ended).
- **Relax**: take only this share of the change that one tick brings.
- **Momentum**: add this share of its own pins' change in the last tick. Starts from 0 at every sample.

Each part computes all of these only from the waves that reached its own pins (this tick, the last tick, and the end of the last two samples). The line resistances stay as they are (half the port resistance; 500 Ω for diodes and transistors).

## How it was checked

- The error is the largest difference from the answer of the same circuit run with 400 ticks, divided by that answer's peak-to-peak. The first stretch (while sources and capacitors settle) is left out.
- 4, 6, 8, 10, 12, 16, 20, 24, 32, 48, 64, 96 and 128 ticks were tried in order, counting the first one with an error of 0.1% or less.
- The antenna and the IF stage run at 10 MHz for 3000 samples (the first 1000 left out); the others at 48 kHz for 1200 samples (the first 200 left out).
- The IF stage is fed a made-up 0.2 V AM wave at 455 kHz and a supply that rises to 9 V in 50 µs. It is not the real waveform from the front of the radio.
- `python -m experiments.part_rules` prints the table (about 15 minutes).

| Circuit | Current computation | Per-part constants |
| --- | --- | --- |
| Antenna (10 MHz) | 8 | 6 |
| IF stage (10 MHz) | 48 | 48 |
| Common-emitter amplifier | 32 | 20 |
| Diode detector | 12 | 10 |
| LC low-pass | 4 | 4 |
| Twin-T | 20 | 20 |
| Clipper | 10 | 10 |
| Voltage doubler | 96 | 96 |

The constants were chosen on 4 circuits (antenna, IF stage, amplifier, detector). The other 4 (LC low-pass, twin-T, clipper, voltage doubler) were not used for choosing them, only for checking.

## Circuits that did not improve

One tick was turned into a matrix by finite differences, and among the parts of the error that show in the node voltages, the factor of the slowest one was found.

| Circuit | Factor per tick | Ticks to cut the error to 1/1000 |
| --- | --- | --- |
| LC low-pass | 0.06 | about 3 |
| Antenna | 0.11 | about 3 |
| Common-emitter amplifier | 0.82 | about 35 |
| IF stage (most moments) | 0.71 | about 20 |
| IF stage (when the transistor starts to conduct) | 0.91 | about 77 |
| Voltage doubler | 0.90 to 0.91 | about 70 |

- The slow part appears where **a series capacitor faces a nearly open node (a diode that is off, a large resistor) and nothing on its other side takes up the wave**. The error goes back and forth across the capacitor and shrinks slowly.
- In the voltage doubler, lowering the source's internal resistance from 50 Ω to 1 Ω brought the factor from 0.91 to 0.30. Changing the diode's line resistance hardly changed it (0.911 → 0.910).
- This part is set by how the neighbouring parts combine. It is hard for a part to fix it by looking only at its own pins (an inference).

## Methods that did not help

All were tried in a form where a part or a net decides from its own information.

- Aitken acceleration (extrapolate every 3 ticks): no circuit reached 0.1%.
- Shrink the relax share each time the change on its own pin flips direction: the same or slower.
- Set a diode's line resistance to its own small-signal resistance at the last sample: diverged in the IF stage and the detector.
- Set the line resistance of capacitors and inductors equal to their own port resistance: the IF stage (48 → 24) and the voltage doubler (96 → 48) got faster, but the antenna (8 → 16), the LC low-pass (4 → 10) and the detector (12 → 16) got slower. Not taken, under the rule of one value for every circuit.
- A part measures the resistance on the other side from the voltage and current on its own pins and moves its line resistance toward it: even with a narrow range, the same or slower except for the voltage doubler.
- A net decides line resistances from its own lines (parallel of the other lines, geometric mean): all slower, and some diverged in the amplifier, the IF stage and the voltage doubler.
- Add 0.01 to 1 Ω of series resistance (ESR) to the capacitors: the ticks hardly changed.

## Effect on the FPGA (estimate)

There is no Verilog yet, so nothing was synthesized. The following is an estimate.

- **Predict 0.5**: each pin keeps the waves at the end of the last two samples and computes `w1 + (w1 - w2) / 2` once at the start of a sample. 0.5 is only a shift, so no multiplier is needed. One addition and one subtraction, and two more registers per pin.
- **Relax 0.85 for diodes and momentum 0.2 for diodes and transistors** multiply by a constant every tick. One more register per pin holds the last tick's wave. The constant multiply needs a multiplier, or shifts and additions (for example 0.85 ≒ 1 − 1/8 − 1/32, 0.2 ≒ 1/8 + 1/16 + 1/128). Whether the approximated values give the same ticks was not checked.
- Resistors and inductors do not change.

## Not checked yet

- Running on real hardware and in Verilog.
- The fixed-point model (`wavesim/fixed_sim.py`) does not have it. That model has no diodes or transistors, so only predict applies there.
- The IF stage fed with the real waveform (the output of the radio's front stages).
- The positive-feedback circuits (astable, Colpitts and Schmitt in note 07) and the whole medium-wave AM radio.
- Constants approximated by shifts.
