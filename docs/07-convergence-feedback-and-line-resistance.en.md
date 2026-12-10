# Convergence theory, positive-feedback circuits and line resistance

English translation of [07-収束の理論と正帰還の回路と線の抵抗.md](07-収束の理論と正帰還の回路と線の抵抗.md). The Japanese note is the original.

Written: 2026-12-11

A record of working through items 1 to 3 of "Order to try" in [06-concerns-and-improvements.en.md](06-concerns-and-improvements.en.md).

1. Pin down convergence in theory
2. Try positive-feedback circuits
3. Set the line resistance automatically

The numbers are the output of `experiments/convergence_theory.py`, `experiments/feedback_circuits.py` and `experiments/link_resistance.py`.
The tests are `tests/test_tick_matrix.py`, `tests/test_feedback.py` and `tests/test_links.py`.

## Conclusion

- **A linear circuit (voltage sources, R, C, L) always converges for any line resistance, as long as it is positive.** Parts do not increase the power of the waves,
  and nets keep the power, so the power of the error does not grow from tick to tick. The outline of a proof is written below, and it was also checked numerically on 6 circuits.
- **There are "number of parts − number of nets" waves that do not die out.** They only flip sign every tick, and the currents and net voltages stay 0, so they do not show in the output.
  Running the integer model for 1.28 M ticks, no rounding error built up in these waves (0 LSB).
- **The same argument works for diodes. It does not work for transistors.** Transistors amplify, so there is no theoretical guarantee.
- **The 3 positive-feedback circuits (Schmitt trigger, astable multivibrator, Colpitts oscillator) neither diverged nor ran away.**
  With more ticks they approach the LTspice answer. It was the SPICE-style computation used for checking (`reference.py`) that stopped,
  with Newton's method failing to converge on the Schmitt trigger and the astable multivibrator.
- **With the transistor line resistance set to a flat 500 Ω, circuits that saturate need 256 ticks or more.**
  Matching each pin to "the parallel of the `R` of the parts connected to the same net" made 64 to 128 ticks enough.
- **In a circuit without loops, setting the line resistance the way WDF does brings the error to 0 in about twice the depth in ticks.**
  A chain of 64 resistors went from 13874 ticks to 65 ticks, and a 10 Ω and 10 MΩ divider from 184 ticks to 2 ticks. The answers do not change.

How this answers the concerns in 06:

| Concern in 06 | What was found |
| --- | --- |
| No guarantee of convergence | Guaranteed for linear circuits. The argument works for diodes (no rigorous proof written). Still no guarantee for transistors |
| Positive-feedback circuits not tried | Tried on 3 circuits; all settled |
| Convergence might break with transistors | It did not break. But it is slow when the line resistance does not match |
| The number of ticks changes a lot with the shape of the circuit | Solved for circuits without loops by how the line resistance is set. Unsolved for circuits with loops |

## Convergence theory

### Symbols

Each pin has one line, and the line resistance is written `z`. Two waves travel along the line.

- `a`: the wave from the net to the part
- `b`: the wave from the part to the net
- The pin voltage is `v = a + b`, and the current flowing from the pin into the part is `i = (a − b) / z`

Define the power of a wave as `a² / z`. On one line, "power into the part − power out of the part" is `(a² − b²) / z = v·i`,
which equals the power the part receives from that pin.

### The power of the error does not grow in one tick

Call the difference between the present waves and the waves they settle to the "error". In a linear circuit, the error moves as the waves of the same circuit with every source set to 0.
With the sources at 0, every part is just a resistance `R` (for C and L, the equivalent resistance of the trapezoidal rule).

- **Part**: the total power it receives from its 2 pins is `R·i²`, which is 0 or more. So the power of the outgoing waves is at most the power of the incoming waves.
- **Net**: it returns waves so that the voltages of the connected pins are equal and the currents sum to 0. Power is neither lost nor gained.
  A GND pin only returns the wave with its sign flipped, which also keeps the power.

One tick is "all parts, then all nets", so the power of the error does not grow in one tick. This holds for any value of line resistance, as long as it is positive.

### The error that does not die out does not show in the output

The only errors whose power does not decrease are those with `i = 0` in every part. Then the waves on the 2 pins of a part are equal (written `u`), and the part returns the waves unchanged.
The net computation returns to the start when repeated twice, so the only eigenvalues left for such errors are +1 or −1.

- **+1 (an error that does not change)**: if the connected circuit has a GND, the only one is 0. So the settled state is unique.
- **−1 (an error that flips sign every tick)**: sets of `u` for which the sum of `u / z` is 0 at every net. The unknowns are the number of parts and the conditions the number of nets, so
  there are "number of parts − number of nets" of them (this is the number of independent loops in the circuit).

A −1 wave has zero current in every part and zero voltage at every net. It shows neither in the state of C and L nor in the output.
The waves the sources make are orthogonal to these waves, so if the waves start from 0, they are not excited either.

All other eigenvalues have absolute value less than 1. So the net voltages and part currents always converge to the answer obtained by solving the whole circuit with the trapezoidal rule.
The speed of convergence is set by the largest absolute value among the other eigenvalues.

### Checked numerically

One tick was examined as a matrix (`wavesim/tick_matrix.py`; a matrix built by sending waves one at a time, used only for this examination).
The line resistance took 3 values: 0.1, 0.5 and 2 times the `R` of the part.

| Circuit | Maximum power ratio | Number of −1 eigenvalues | Parts − nets | Largest other eigenvalue (0.5 times) | Measured ratio per tick |
| --- | --- | --- | --- | --- | --- |
| Bridge circuit | 1.000000000000 | 4 | 4 | 0.1563 | 0.1574 |
| Ringing bridge circuit | 1.000000000000 | 4 | 4 | 0.4108 | 0.4142 |
| LC low-pass | 1.000000000000 | 4 | 4 | 0.0637 | 0.0637 |
| Twin-T | 1.000000000000 | 4 | 4 | 0.6569 | 0.6557 |
| RC ladder, 8 stages | 1.000000000000 | 8 | 8 | 0.1632 | 0.1549 |
| Resistor chain, 4 resistors | 1.000000000000 | 1 | 1 | 0.8132 | 0.8132 |
| Resistor chain, 16 resistors | 1.000000000000 | 1 | 1 | 0.9831 | 0.9831 |

- The power ratio was 1 to 12 digits for all 3 line resistances.
- The largest other eigenvalue matches the measured "how many times the error is multiplied in one tick" in [04-how-the-computation-works.en.md](04-how-the-computation-works.en.md).
- With the line resistance at 2 times, the largest eigenvalue of the bridge circuit, LC low-pass, twin-T and RC ladder all come to 0.7746 (= √0.6).
  This is because the reflection coefficient of the part, `(4R − R) / (4R + R) = 0.6`, applies once every 2 ticks.

Fig. 7-1 is the error of the net voltages when 1 V is applied to the voltage source of the bridge circuit and the waves start from 0.
The vertical axis is logarithmic, and the slope of each straight line is the ratio per tick (0.84 at 0.1 times, 0.16 at 0.5 times, 0.77 at 2 times).
For every line resistance the error shrinks without growing, and it goes to the same place.

```graph
# Graph (tommie-fence graph fence)
title: Fig. 7-1 Error of the bridge circuit and the number of ticks
lang: en
x: Ticks 0..60
y: Error V log 1e-12..1
lines:
  Line resistance 0.1× V:
    - 1 7.827e-01
    - 2 6.273e-01
    - 3 5.237e-01
    - 4 4.200e-01
    - 5 3.507e-01
    - 6 2.815e-01
    - 7 2.352e-01
    - 8 1.889e-01
    - 9 1.579e-01
    - 10 1.269e-01
    - 11 1.061e-01
    - 12 8.535e-02
    - 13 7.142e-02
    - 14 5.749e-02
    - 15 4.813e-02
    - 16 3.877e-02
    - 17 3.247e-02
    - 18 2.618e-02
    - 19 2.194e-02
    - 20 1.770e-02
    - 21 1.485e-02
    - 22 1.199e-02
    - 23 1.006e-02
    - 24 8.131e-03
    - 25 6.826e-03
    - 26 5.522e-03
    - 27 4.638e-03
    - 28 3.756e-03
    - 29 3.156e-03
    - 30 2.559e-03
    - 31 2.151e-03
    - 32 1.746e-03
    - 33 1.468e-03
    - 34 1.198e-03
    - 35 1.020e-03
    - 36 8.729e-04
    - 37 7.420e-04
    - 38 6.345e-04
    - 39 5.389e-04
    - 40 4.602e-04
    - 41 3.907e-04
    - 42 3.333e-04
    - 43 2.828e-04
    - 44 2.410e-04
    - 45 2.044e-04
    - 46 1.740e-04
    - 47 1.475e-04
    - 48 1.254e-04
    - 49 1.063e-04
    - 50 9.034e-05
    - 51 7.653e-05
    - 52 6.500e-05
    - 53 5.504e-05
    - 54 4.671e-05
    - 55 3.955e-05
    - 56 3.355e-05
    - 57 2.840e-05
    - 58 2.407e-05
    - 59 2.037e-05
    - 60 1.726e-05
  Line resistance 0.5× V:
    - 1 4.720e-01
    - 2 4.923e-02
    - 3 8.465e-03
    - 4 1.062e-03
    - 5 2.038e-04
    - 6 2.696e-05
    - 7 4.832e-06
    - 8 6.778e-07
    - 9 1.157e-07
    - 10 1.686e-08
    - 11 2.788e-09
    - 12 4.167e-10
    - 13 6.753e-11
    - 14 1.026e-11
    - 15 1.641e-12
    - 16 1.000e-12
    - 17 1.000e-12
    - 18 1.000e-12
    - 19 1.000e-12
    - 20 1.000e-12
    - 21 1.000e-12
    - 22 1.000e-12
    - 23 1.000e-12
    - 24 1.000e-12
    - 25 1.000e-12
    - 26 1.000e-12
    - 27 1.000e-12
    - 28 1.000e-12
    - 29 1.000e-12
    - 30 1.000e-12
    - 31 1.000e-12
    - 32 1.000e-12
    - 33 1.000e-12
    - 34 1.000e-12
    - 35 1.000e-12
    - 36 1.000e-12
    - 37 1.000e-12
    - 38 1.000e-12
    - 39 1.000e-12
    - 40 1.000e-12
    - 41 1.000e-12
    - 42 1.000e-12
    - 43 1.000e-12
    - 44 1.000e-12
    - 45 1.000e-12
    - 46 1.000e-12
    - 47 1.000e-12
    - 48 1.000e-12
    - 49 1.000e-12
    - 50 1.000e-12
    - 51 1.000e-12
    - 52 1.000e-12
    - 53 1.000e-12
    - 54 1.000e-12
    - 55 1.000e-12
    - 56 1.000e-12
    - 57 1.000e-12
    - 58 1.000e-12
    - 59 1.000e-12
    - 60 1.000e-12
  Line resistance 2× V:
    - 1 1.923e-01
    - 2 5.535e-01
    - 3 1.294e-01
    - 4 3.184e-01
    - 5 1.148e-01
    - 6 1.790e-01
    - 7 8.404e-02
    - 8 9.871e-02
    - 9 5.451e-02
    - 10 5.622e-02
    - 11 3.203e-02
    - 12 4.292e-02
    - 13 1.706e-02
    - 14 3.032e-02
    - 15 8.051e-03
    - 16 2.009e-02
    - 17 3.145e-03
    - 18 1.258e-02
    - 19 2.482e-03
    - 20 7.462e-03
    - 21 1.967e-03
    - 22 4.190e-03
    - 23 1.431e-03
    - 24 2.217e-03
    - 25 9.792e-04
    - 26 1.094e-03
    - 27 6.380e-04
    - 28 4.934e-04
    - 29 3.992e-04
    - 30 2.931e-04
    - 31 2.413e-04
    - 32 1.834e-04
    - 33 1.417e-04
    - 34 1.119e-04
    - 35 8.124e-05
    - 36 6.627e-05
    - 37 5.260e-05
    - 38 3.787e-05
    - 39 4.118e-05
    - 40 2.075e-05
    - 41 2.962e-05
    - 42 1.081e-05
    - 43 1.992e-05
    - 44 5.274e-06
    - 45 1.264e-05
    - 46 2.344e-06
    - 47 7.598e-06
    - 48 1.258e-06
    - 49 4.326e-06
    - 50 1.110e-06
    - 51 2.325e-06
    - 52 8.258e-07
    - 53 1.170e-06
    - 54 5.480e-07
    - 55 5.572e-07
    - 56 3.299e-07
    - 57 3.682e-07
    - 58 1.796e-07
    - 59 2.396e-07
    - 60 8.590e-08
colors:
  Line resistance 0.1× V: green
  Line resistance 0.5× V: red
  Line resistance 2× V: blue
notes:
  - text below: The line resistance as a multiple of the part's R.\n1 pV is the floor set by rounding in the computation
```

![Graph](out/graph/07-convergence-feedback-and-line-resistance.en-1.svg)

### In the integer model, no error builds up in the waves that do not die out

A −1 wave does not decay, so if rounding error is added every tick, it might build up.
The integer model (24 bits, net weights 17 bits) was run with a 1 kHz sine wave for 1.28 M ticks, and the −1 component of the waves was extracted.

| Circuit | Rounding | −1 component after 1.28 M ticks |
| --- | --- | --- |
| Bridge circuit | Round to nearest | 0.0 LSB |
| Bridge circuit | Truncate | 0.0 LSB |
| Twin-T | Round to nearest | 0.0 LSB |
| Twin-T | Truncate | 0.0 LSB |

The reason it does not build up follows from the equations. The rounding error of a part enters its 2 pins in the form `−δ` and `+δ`, and the rounding error of a net enters all its pins with the same value.
Both are orthogonal to the −1 waves. This holds, however, only when the line resistances of the 2 pins of a part are equal.
When line resistances that differ per pin (later section) are made integer, this needs to be checked again. This measurement is not a test.

### Diodes and transistors

- **Diode**: when the voltage rises, the current increases (monotonic). For the difference of 2 states, `Δv·Δi ≥ 0` holds, so
  "the power of the difference of 2 sets of waves does not grow" can be said in the same way as for linear parts. The distance to the settled state does not grow, and only invisible waves can remain.
  The argument goes only this far; no rigorous proof is written. That the 3 circuits detector, clipper and voltage doubler settle was checked earlier.
- **Transistor**: a small power at the base controls a large power at the collector. No equation corresponding to `Δv·Δi ≥ 0` holds, so this argument cannot be used.
  There is no guarantee, and circuits were tried as in the next section.

## Positive-feedback circuits

Three circuits with positive feedback through transistors (2SC1815) were added (`wavesim/netlist.py`; the LTspice netlists are in `spice/`).
In all of them the 9 V supply is switched on in one sample, and they run at 48 kHz.

| Circuit | Definition | Form of positive feedback | What is observed |
| --- | --- | --- | --- |
| Schmitt trigger | `SCHMITT` | 2 transistors share an emitter resistor. No C or L | The input voltages at which the output switches (the input is a triangle wave 0 V → 5 V → 0 V, 50 ms) |
| Astable multivibrator | `ASTABLE` | 2 transistors cross-coupled through 100 nF and 110 nF | Frequency and swing of the Q1 collector |
| Colpitts oscillator | `COLPITTS` | The emitter drives a resonant circuit of 10 mH and two 2.2 µF | Frequency and swing of the emitter |

Two transistor line resistances were compared.

- **500 Ω**: the fixed value used so far. The same for all 3 pins
- **Matched to neighbors**: for each pin, the parallel of the `R` of the 2-pin parts connected to the same net (for C and L, the equivalent resistance of the trapezoidal rule).
  The GND pin gets the smallest value among the other pins of the same transistor (`match_transistor_links` of `WaveNetwork`).
  The rule looks only at the pin's own net, so no matrix is needed

### Schmitt trigger

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. 7-2 Schmitt trigger
parts:
  Vin: sine 1,5 1,7
  Rs: resistor 1,4 3,4 50
  Rb: resistor 3,4 5,4 10k
  Q1: npn 7,4 2SC1815
  Rc1: resistor 7,1 7,3 4.7k
  R1: resistor 8,3 10,3 22k
  R2: resistor 10,4 10,6 47k
  Q2: npn 12,4 2SC1815
  Rc2: resistor 12,1 12,3 2.2k
  Re: resistor 8,7 8,9 1k
  Vcc: battery 14,1 14,9 9
  G1: ground 1,9
wires:
  - 1,5 -- 1,4
  - 1,7 -- 1,9
  - 5,4 -- Q1.B
  - Q1.C -- 7,3
  - 7,3 -- 8,3
  - 10,3 -- 10,4
  - 10,4 -- Q2.B
  - Q2.C -- 12,3
  - Q1.E -- 7,7
  - Q2.E -- 12,7
  - 7,7 -- 12,7
  - 10,6 -- 10,9
  - 7,1 -- 14,1
  - 1,9 -- 14,9
notes:
  - text 3,4.6 small blue center: in
  - text 7.6,2.6 small blue center: c1
  - text 10.6,3.6 small blue center: b2
  - text 12.6,2.6 small blue center: out
  - text 9,6.6 small blue center: e
style:
  pitch: 1.2
```

![Schematic](out/circuit/07-convergence-feedback-and-line-resistance.en-1.svg)

In LTspice, the input voltages at which the output switches are 3.858 V going up and 2.046 V going down (values read on the 48 kHz grid; one sample of the triangle wave is 4.2 mV).

| Line resistance | Ticks | Input voltages at switching (up, down) | Difference from LTspice, excluding around the switching |
| --- | --- | --- | --- |
| 500 Ω | 16 | Switches wrongly right after power-on | 2.7 V |
| 500 Ω | 32 | 3.862 V, 2.033 V | 18 mV |
| 500 Ω | 64 | 3.858 V, 2.042 V | 0.41 mV |
| 500 Ω | 128 | 3.858 V, 2.042 V | 0.7 µV |
| Matched to neighbors | 16 | 3.862 V, 2.042 V | 0.68 mV |
| Matched to neighbors | 32 | 3.858 V, 2.042 V | 0.07 mV |
| Matched to neighbors | 64 | 3.858 V, 2.046 V | 0.06 mV |

Fig. 7-3 shows the input triangle wave and the output (collector of Q2). When the input goes above 3.86 V, the output rises from 2.9 V to 9 V, and when it falls below 2.05 V, the output goes back.
The WDF is 32 ticks with the lines matched to neighbors.

```graph
# Graph (tommie-fence graph fence)
title: Fig. 7-3 Input and output of the Schmitt trigger
lang: en
x: Time ms 0..50
y: Voltage V 0..10
lines:
  Input V: 5*(1-abs(x/25-1))
  LTspice output V:
    - 0.0000 0.0000
    - 0.2500 2.9359
    - 0.5000 2.9359
    - 0.7500 2.9359
    - 1.0000 2.9359
    - 1.2500 2.9359
    - 1.5000 2.9359
    - 1.7500 2.9359
    - 2.0000 2.9359
    - 2.2500 2.9359
    - 2.5000 2.9359
    - 2.7500 2.9359
    - 3.0000 2.9359
    - 3.2500 2.9359
    - 3.5000 2.9359
    - 3.7500 2.9359
    - 4.0000 2.9359
    - 4.2500 2.9359
    - 4.5000 2.9359
    - 4.7500 2.9359
    - 5.0000 2.9359
    - 5.2500 2.9359
    - 5.5000 2.9359
    - 5.7500 2.9359
    - 6.0000 2.9359
    - 6.2500 2.9359
    - 6.5000 2.9359
    - 6.7500 2.9359
    - 7.0000 2.9359
    - 7.2500 2.9359
    - 7.5000 2.9359
    - 7.7500 2.9359
    - 8.0000 2.9359
    - 8.2500 2.9359
    - 8.5000 2.9359
    - 8.7500 2.9359
    - 9.0000 2.9359
    - 9.2500 2.9359
    - 9.5000 2.9359
    - 9.7500 2.9359
    - 10.0000 2.9359
    - 10.2500 2.9359
    - 10.5000 2.9359
    - 10.7500 2.9359
    - 11.0000 2.9359
    - 11.2500 2.9359
    - 11.5000 2.9359
    - 11.7500 2.9359
    - 12.0000 2.9359
    - 12.2500 2.9359
    - 12.5000 2.9359
    - 12.7500 2.9359
    - 13.0000 2.9359
    - 13.2500 2.9359
    - 13.5000 2.9359
    - 13.7500 2.9359
    - 14.0000 2.9359
    - 14.2500 2.9359
    - 14.5000 2.9359
    - 14.7500 2.9359
    - 15.0000 2.9359
    - 15.2500 2.9359
    - 15.5000 2.9359
    - 15.7500 2.9359
    - 16.0000 2.9359
    - 16.2500 2.9359
    - 16.5000 2.9359
    - 16.7500 2.9360
    - 17.0000 2.9365
    - 17.2500 2.9398
    - 17.5000 2.9525
    - 17.7500 2.9785
    - 18.0000 3.0138
    - 18.2500 3.0546
    - 18.5000 3.0992
    - 18.7500 3.1477
    - 19.0000 3.2019
    - 19.2500 3.2792
    - 19.5000 8.9985
    - 19.7500 8.9985
    - 20.0000 8.9985
    - 20.2500 8.9985
    - 20.5000 8.9985
    - 20.7500 8.9985
    - 21.0000 8.9985
    - 21.2500 8.9985
    - 21.5000 8.9985
    - 21.7500 8.9985
    - 22.0000 8.9985
    - 22.2500 8.9985
    - 22.5000 8.9985
    - 22.7500 8.9985
    - 23.0000 8.9985
    - 23.2500 8.9985
    - 23.5000 8.9985
    - 23.7500 8.9985
    - 24.0000 8.9985
    - 24.2500 8.9985
    - 24.5000 8.9985
    - 24.7500 8.9985
    - 25.0000 8.9985
    - 25.2500 8.9985
    - 25.5000 8.9985
    - 25.7500 8.9985
    - 26.0000 8.9985
    - 26.2500 8.9985
    - 26.5000 8.9985
    - 26.7500 8.9985
    - 27.0000 8.9985
    - 27.2500 8.9985
    - 27.5000 8.9985
    - 27.7500 8.9985
    - 28.0000 8.9985
    - 28.2500 8.9985
    - 28.5000 8.9985
    - 28.7500 8.9985
    - 29.0000 8.9985
    - 29.2500 8.9985
    - 29.5000 8.9985
    - 29.7500 8.9985
    - 30.0000 8.9985
    - 30.2500 8.9985
    - 30.5000 8.9985
    - 30.7500 8.9984
    - 31.0000 8.9984
    - 31.2500 8.9984
    - 31.5000 8.9984
    - 31.7500 8.9984
    - 32.0000 8.9984
    - 32.2500 8.9984
    - 32.5000 8.9984
    - 32.7500 8.9984
    - 33.0000 8.9984
    - 33.2500 8.9984
    - 33.5000 8.9984
    - 33.7500 8.9984
    - 34.0000 8.9984
    - 34.2500 8.9984
    - 34.5000 8.9984
    - 34.7500 8.9984
    - 35.0000 8.9984
    - 35.2500 8.9984
    - 35.5000 8.9984
    - 35.7500 8.9984
    - 36.0000 8.9984
    - 36.2500 8.9984
    - 36.5000 8.9984
    - 36.7500 8.9984
    - 37.0000 8.9984
    - 37.2500 8.9984
    - 37.5000 8.9984
    - 37.7500 8.9984
    - 38.0000 8.9984
    - 38.2500 8.9984
    - 38.5000 8.9984
    - 38.7500 8.9985
    - 39.0000 8.9985
    - 39.2500 8.9986
    - 39.5000 8.9986
    - 39.7500 8.9896
    - 40.0000 2.9359
    - 40.2500 2.9359
    - 40.5000 2.9359
    - 40.7500 2.9359
    - 41.0000 2.9359
    - 41.2500 2.9359
    - 41.5000 2.9359
    - 41.7500 2.9359
    - 42.0000 2.9359
    - 42.2500 2.9359
    - 42.5000 2.9359
    - 42.7500 2.9359
    - 43.0000 2.9359
    - 43.2500 2.9359
    - 43.5000 2.9359
    - 43.7500 2.9359
    - 44.0000 2.9359
    - 44.2500 2.9359
    - 44.5000 2.9359
    - 44.7500 2.9359
    - 45.0000 2.9359
    - 45.2500 2.9359
    - 45.5000 2.9359
    - 45.7500 2.9359
    - 46.0000 2.9359
    - 46.2500 2.9359
    - 46.5000 2.9359
    - 46.7500 2.9359
    - 47.0000 2.9359
    - 47.2500 2.9359
    - 47.5000 2.9359
    - 47.7500 2.9359
    - 48.0000 2.9359
    - 48.2500 2.9359
    - 48.5000 2.9359
    - 48.7500 2.9359
    - 49.0000 2.9359
    - 49.2500 2.9359
    - 49.5000 2.9359
    - 49.7500 2.9359
    - 50.0000 2.9359
data: 07-wdf-schmitt.csv computed
colors:
  Input V: magenta
  LTspice output V: blue
  WDF 32 tick V: red
notes:
  - text below: ○ is the WDF (32 ticks) value every 0.5 ms
```

![Graph](out/graph/07-convergence-feedback-and-line-resistance.en-2.svg)

- The circuit has no C or L, so within one sample the computation is "solve a DC circuit with positive feedback by tick iteration alone". It still settled.
- At the moment of switching, the answer jumps to another stable state. The tick iteration started from the waves of the previous sample and moved to the new state on its own.
- Matched to neighbors, even 16 ticks get the switching voltages right to within one sample (4 mV).

### Astable multivibrator

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. 7-4 Astable multivibrator
parts:
  Rc1: resistor 2,1 2,3 2.2k
  Rb2: resistor 5,1 5,3 47k
  Rb1: resistor 7,1 7,3 47k
  Rc2: resistor 10,1 10,3 2.2k
  Ca: capacitor 2,3 5,3 100n
  Cb: capacitor 7,3 10,3 110n
  Q1: npn 2,6 2SC1815 mirror
  Q2: npn 10,6 2SC1815
  Vcc: battery 12,1 12,8 9
  G1: ground 2,8
wires:
  - 2,3 -- Q1.C
  - 10,3 -- Q2.C
  - 5,3 -- 8,6
  - 8,6 -- Q2.B
  - 7,3 -- 4,6
  - 4,6 -- Q1.B
  - Q1.E -- 2,8
  - Q2.E -- 10,8
  - 2,1 -- 12,1
  - 2,8 -- 12,8
notes:
  - text 1.4,3.6 small blue center: c1
  - text 10.6,3.6 small blue center: c2
style:
  pitch: 1.2
```

![Schematic](out/circuit/07-convergence-feedback-and-line-resistance.en-2.svg)

LTspice gives 141.14 Hz, and the collector swings from 0.014 V to 8.996 V.

| Line resistance | Ticks | Frequency | Collector swing |
| --- | --- | --- | --- |
| 500 Ω | 32 | 143.29 Hz | −2.886 V to 8.977 V |
| 500 Ω | 64 | 136.36 Hz | −2.497 V to 8.982 V |
| 500 Ω | 128 | 145.33 Hz | −0.161 V to 8.994 V |
| 500 Ω | 256 | 139.53 Hz | 0.010 V to 8.989 V |
| Matched to neighbors | 32 | 140.45 Hz | −1.369 V to 9.025 V |
| Matched to neighbors | 64 | 138.13 Hz | 0.001 V to 8.995 V |
| Matched to neighbors | 128 | 141.18 Hz | 0.014 V to 8.995 V |
| Matched to neighbors | 256 | 141.18 Hz | 0.014 V to 8.996 V |

Fig. 7-5 is the collector voltage from 20 ms to 40 ms. Red (lines matched to neighbors, 128 ticks) has the same period and waveform as LTspice, shifted only in time by about 1.7 ms.
This is because the difference in how it starts, which transistor switches first after power-on, stays as it is.
Green (500 Ω, 64 ticks) has a period 3% longer, and the shift keeps growing.

```graph
# Graph (tommie-fence graph fence)
title: Fig. 7-5 Q1 collector (c1) of the astable multivibrator
lang: en
x: Time ms 20..40
y: Voltage V -1..10
lines:
  Vcc V: 9
  LTspice V:
    - 20.0000 0.0278
    - 20.1000 0.0325
    - 20.2000 0.0374
    - 20.3000 0.0419
    - 20.4000 0.0459
    - 20.5000 0.0493
    - 20.6000 0.0519
    - 20.7000 0.0539
    - 20.8000 0.0554
    - 20.9000 0.0564
    - 21.0000 0.0571
    - 21.1000 0.0576
    - 21.2000 0.0579
    - 21.3000 0.0581
    - 21.4000 0.0582
    - 21.5000 0.0583
    - 21.6000 0.0583
    - 21.7000 0.0584
    - 21.8000 0.0584
    - 21.9000 0.0584
    - 22.0000 0.0583
    - 22.1000 0.0583
    - 22.2000 0.0583
    - 22.3000 0.0583
    - 22.4000 0.0583
    - 22.5000 0.0582
    - 22.6000 0.0582
    - 22.7000 0.0582
    - 22.8000 0.0582
    - 22.9000 0.0583
    - 23.0000 1.9964
    - 23.1000 4.5443
    - 23.2000 6.1644
    - 23.3000 7.1937
    - 23.4000 7.8481
    - 23.5000 8.2648
    - 23.6000 8.5297
    - 23.7000 8.6986
    - 23.8000 8.8062
    - 23.9000 8.8747
    - 24.0000 8.9185
    - 24.1000 8.9463
    - 24.2000 8.9641
    - 24.3000 8.9755
    - 24.4000 8.9827
    - 24.5000 8.9873
    - 24.6000 8.9902
    - 24.7000 8.9921
    - 24.8000 8.9933
    - 24.9000 8.9941
    - 25.0000 8.9946
    - 25.1000 8.9949
    - 25.2000 8.9951
    - 25.3000 8.9952
    - 25.4000 8.9953
    - 25.5000 8.9954
    - 25.6000 8.9954
    - 25.7000 8.9955
    - 25.8000 8.9955
    - 25.9000 8.9955
    - 26.0000 8.9955
    - 26.1000 8.9955
    - 26.2000 8.9955
    - 26.3000 8.9955
    - 26.4000 8.9955
    - 26.5000 8.9955
    - 26.6000 8.9954
    - 26.7000 0.0143
    - 26.8000 0.0168
    - 26.9000 0.0200
    - 27.0000 0.0240
    - 27.1000 0.0285
    - 27.2000 0.0333
    - 27.3000 0.0380
    - 27.4000 0.0425
    - 27.5000 0.0465
    - 27.6000 0.0497
    - 27.7000 0.0523
    - 27.8000 0.0542
    - 27.9000 0.0556
    - 28.0000 0.0565
    - 28.1000 0.0572
    - 28.2000 0.0576
    - 28.3000 0.0579
    - 28.4000 0.0581
    - 28.5000 0.0582
    - 28.6000 0.0583
    - 28.7000 0.0583
    - 28.8000 0.0584
    - 28.9000 0.0584
    - 29.0000 0.0584
    - 29.1000 0.0583
    - 29.2000 0.0583
    - 29.3000 0.0583
    - 29.4000 0.0583
    - 29.5000 0.0583
    - 29.6000 0.0582
    - 29.7000 0.0582
    - 29.8000 0.0582
    - 29.9000 0.0582
    - 30.0000 0.0587
    - 30.1000 2.4435
    - 30.2000 4.8299
    - 30.3000 6.3456
    - 30.4000 7.3088
    - 30.5000 7.9217
    - 30.6000 8.3112
    - 30.7000 8.5594
    - 30.8000 8.7175
    - 30.9000 8.8182
    - 31.0000 8.8824
    - 31.1000 8.9234
    - 31.2000 8.9495
    - 31.3000 8.9661
    - 31.4000 8.9767
    - 31.5000 8.9835
    - 31.6000 8.9878
    - 31.7000 8.9906
    - 31.8000 8.9923
    - 31.9000 8.9935
    - 32.0000 8.9942
    - 32.1000 8.9946
    - 32.2000 8.9949
    - 32.3000 8.9951
    - 32.4000 8.9953
    - 32.5000 8.9953
    - 32.6000 8.9954
    - 32.7000 8.9954
    - 32.8000 8.9955
    - 32.9000 8.9955
    - 33.0000 8.9955
    - 33.1000 8.9955
    - 33.2000 8.9955
    - 33.3000 8.9955
    - 33.4000 8.9955
    - 33.5000 8.9955
    - 33.6000 8.9955
    - 33.7000 8.9951
    - 33.8000 0.0146
    - 33.9000 0.0172
    - 34.0000 0.0206
    - 34.1000 0.0246
    - 34.2000 0.0292
    - 34.3000 0.0340
    - 34.4000 0.0387
    - 34.5000 0.0431
    - 34.6000 0.0470
    - 34.7000 0.0501
    - 34.8000 0.0526
    - 34.9000 0.0544
    - 35.0000 0.0557
    - 35.1000 0.0566
    - 35.2000 0.0573
    - 35.3000 0.0577
    - 35.4000 0.0580
    - 35.5000 0.0581
    - 35.6000 0.0583
    - 35.7000 0.0583
    - 35.8000 0.0583
    - 35.9000 0.0584
    - 36.0000 0.0584
    - 36.1000 0.0583
    - 36.2000 0.0583
    - 36.3000 0.0583
    - 36.4000 0.0583
    - 36.5000 0.0583
    - 36.6000 0.0583
    - 36.7000 0.0582
    - 36.8000 0.0582
    - 36.9000 0.0582
    - 37.0000 0.0582
    - 37.1000 0.0598
    - 37.2000 2.8643
    - 37.3000 5.0968
    - 37.4000 6.5149
    - 37.5000 7.4170
    - 37.6000 7.9900
    - 37.7000 8.3549
    - 37.8000 8.5872
    - 37.9000 8.7352
    - 38.0000 8.8295
    - 38.1000 8.8896
    - 38.2000 8.9279
    - 38.3000 8.9524
    - 38.4000 8.9680
    - 38.5000 8.9779
    - 38.6000 8.9843
    - 38.7000 8.9883
    - 38.8000 8.9909
    - 38.9000 8.9925
    - 39.0000 8.9936
    - 39.1000 8.9943
    - 39.2000 8.9947
    - 39.3000 8.9950
    - 39.4000 8.9952
    - 39.5000 8.9953
    - 39.6000 8.9953
    - 39.7000 8.9954
    - 39.8000 8.9954
    - 39.9000 8.9955
    - 40.0000 8.9955
data: 07-wdf-astable.en.csv computed
colors:
  Vcc V: magenta
  LTspice V: blue
  Matched lines 128 tick V: red
  500 Ω 64 tick V: green
notes:
  - level 0
  - text below: ○ is the WDF value every 0.125 ms
```

![Graph](out/graph/07-convergence-feedback-and-line-resistance.en-3.svg)

- At 500 Ω, while there are not enough ticks, the collector goes down to −2.9 V (this does not happen in the real circuit). Even at 256 ticks the frequency is off by 1.1%.
- Matched to neighbors, the swing matches at 64 ticks (the frequency is 2.1% low), and at 128 ticks the frequency also matches to 0.03%.
- At 16 ticks neither oscillates properly (4261 Hz at 500 Ω, 621 Hz matched to neighbors). Neither diverges.

### Colpitts oscillator

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. 7-6 Colpitts oscillator
parts:
  R1: resistor 2,1 2,4 47k
  R2: resistor 2,4 2,9 47k
  Cc: capacitor 4,4 4,6 1u
  L1: inductor 4,6 4,9 10m
  C1: capacitor 6,6 8,6 2.2u
  Q1: npn 9,4 2SC1815
  Re: resistor 9,6 9,9 2.2k
  C2: capacitor 11,6 11,9 2.2u
  Vcc: battery 13,1 13,9 9
  G1: ground 2,9
wires:
  - 2,4 -- 4,4
  - 4,4 -- Q1.B
  - Q1.C -- 9,1
  - Q1.E -- 9,6
  - 4,6 -- 6,6
  - 8,6 -- 9,6
  - 9,6 -- 11,6
  - 2,1 -- 13,1
  - 2,9 -- 13,9
notes:
  - text 3,3.6 small blue center: b
  - text 5,5.6 small blue center: t
  - text 10,5.6 small blue center: e
style:
  pitch: 1.2
```

![Schematic](out/circuit/07-convergence-feedback-and-line-resistance.en-3.svg)

LTspice gives 1519.57 Hz, with the emitter from −0.600 V to 8.993 V. The SPICE-style computation solved with the same 48 kHz trapezoidal rule gives 1514.33 Hz, from −0.632 V to 9.218 V.
This 0.34% difference is the coarseness of the fixed step, and corresponds to "high-frequency oscillation lags slightly" in [04-how-the-computation-works.en.md](04-how-the-computation-works.en.md). The wave method heads for the latter.

| Line resistance | Ticks | Frequency | Emitter swing |
| --- | --- | --- | --- |
| 500 Ω | 32 | 1509.79 Hz | −0.586 V to 8.929 V |
| 500 Ω | 64 | 1512.93 Hz | −0.621 V to 9.022 V |
| 500 Ω | 256 | 1514.12 Hz | −0.627 V to 9.096 V |
| Matched to neighbors | 32 | 1505.86 Hz | −0.241 V to 9.155 V |
| Matched to neighbors | 64 | 1514.46 Hz | −0.604 V to 9.219 V |
| Matched to neighbors | 128 | 1514.41 Hz | −0.628 V to 9.218 V |

Fig. 7-7 is 5 ms to 12 ms, where the oscillation grows. The WDF is 64 ticks with the lines matched to neighbors. The height of the peaks as the oscillation starts to grow and the 0.34% difference in period come from the coarseness of the fixed 48 kHz step.

```graph
# Graph (tommie-fence graph fence)
title: Fig. 7-7 Start-up of the Colpitts oscillator (emitter e)
lang: en
x: Time ms 5..12
y: Voltage V -1..10
lines:
  Vcc V: 9
  LTspice V:
    - 5.0000 0.0963
    - 5.0250 0.0944
    - 5.0500 0.0980
    - 5.0750 0.1071
    - 5.1000 0.1212
    - 5.1250 0.1396
    - 5.1500 0.1621
    - 5.1750 0.1890
    - 5.2000 0.2246
    - 5.2250 0.2818
    - 5.2500 0.3841
    - 5.2750 0.5573
    - 5.3000 0.7606
    - 5.3250 0.8947
    - 5.3500 0.9120
    - 5.3750 0.8603
    - 5.4000 0.7798
    - 5.4250 0.6863
    - 5.4500 0.5857
    - 5.4750 0.4836
    - 5.5000 0.3856
    - 5.5250 0.2976
    - 5.5500 0.2239
    - 5.5750 0.1688
    - 5.6000 0.1354
    - 5.6250 0.1246
    - 5.6500 0.1384
    - 5.6750 0.1744
    - 5.7000 0.2311
    - 5.7250 0.3051
    - 5.7500 0.3917
    - 5.7750 0.4865
    - 5.8000 0.5837
    - 5.8250 0.6777
    - 5.8500 0.7652
    - 5.8750 0.8784
    - 5.9000 1.3557
    - 5.9250 2.3904
    - 5.9500 2.9553
    - 5.9750 2.8869
    - 6.0000 2.6849
    - 6.0250 2.4196
    - 6.0500 2.1105
    - 6.0750 1.7734
    - 6.1000 1.4275
    - 6.1250 1.0915
    - 6.1500 0.7859
    - 6.1750 0.5252
    - 6.2000 0.3253
    - 6.2250 0.1972
    - 6.2500 0.1448
    - 6.2750 0.1762
    - 6.3000 0.2835
    - 6.3250 0.4629
    - 6.3500 0.7036
    - 6.3750 0.9902
    - 6.4000 1.3085
    - 6.4250 1.6382
    - 6.4500 1.9612
    - 6.4750 2.2587
    - 6.5000 2.5154
    - 6.5250 2.7239
    - 6.5500 3.7511
    - 6.5750 6.1638
    - 6.6000 6.5325
    - 6.6250 6.2064
    - 6.6500 5.7137
    - 6.6750 5.0971
    - 6.7000 4.3868
    - 6.7250 3.6232
    - 6.7500 2.8492
    - 6.7750 2.1096
    - 6.8000 1.4425
    - 6.8250 0.8870
    - 6.8500 0.4741
    - 6.8750 0.2204
    - 6.9000 0.1509
    - 6.9250 0.2564
    - 6.9500 0.5359
    - 6.9750 0.9722
    - 7.0000 1.5357
    - 7.0250 2.2006
    - 7.0500 2.9226
    - 7.0750 3.6626
    - 7.1000 4.3777
    - 7.1250 5.0296
    - 7.1500 5.5751
    - 7.1750 5.9906
    - 7.2000 7.0869
    - 7.2250 8.9673
    - 7.2500 8.7878
    - 7.2750 8.3432
    - 7.3000 7.6938
    - 7.3250 6.8690
    - 7.3500 5.9159
    - 7.3750 4.8902
    - 7.4000 3.8473
    - 7.4250 2.8456
    - 7.4500 1.9420
    - 7.4750 1.1869
    - 7.5000 0.6153
    - 7.5250 0.2724
    - 7.5500 0.1610
    - 7.5750 0.2938
    - 7.6000 0.6617
    - 7.6250 1.2356
    - 7.6500 1.9942
    - 7.6750 2.8821
    - 7.7000 3.8529
    - 7.7250 4.8503
    - 7.7500 5.8186
    - 7.7750 6.6978
    - 7.8000 7.4444
    - 7.8250 8.0120
    - 7.8500 8.4452
    - 7.8750 8.9978
    - 7.9000 8.8718
    - 7.9250 8.5039
    - 7.9500 7.9132
    - 7.9750 7.1341
    - 8.0000 6.2149
    - 8.0250 5.2005
    - 8.0500 4.1529
    - 8.0750 3.1292
    - 8.1000 2.1872
    - 8.1250 1.3742
    - 8.1500 0.7463
    - 8.1750 0.3251
    - 8.2000 0.1398
    - 8.2250 0.1997
    - 8.2500 0.4917
    - 8.2750 1.0133
    - 8.3000 1.7191
    - 8.3250 2.5745
    - 8.3500 3.5296
    - 8.3750 4.5283
    - 8.4000 5.5135
    - 8.4250 6.4309
    - 8.4500 7.2263
    - 8.4750 7.8540
    - 8.5000 8.2859
    - 8.5250 8.9621
    - 8.5500 8.9378
    - 8.5750 8.6437
    - 8.6000 8.1158
    - 8.6250 7.3932
    - 8.6500 6.5053
    - 8.6750 5.5119
    - 8.7000 4.4650
    - 8.7250 3.4238
    - 8.7500 2.4438
    - 8.7750 1.5866
    - 8.8000 0.8908
    - 8.8250 0.3997
    - 8.8500 0.1399
    - 8.8750 0.1164
    - 8.9000 0.3455
    - 8.9250 0.7965
    - 8.9500 1.4504
    - 8.9750 2.2684
    - 9.0000 3.1997
    - 9.0250 4.1956
    - 9.0500 5.1959
    - 9.0750 6.1439
    - 9.1000 6.9851
    - 9.1250 7.6773
    - 9.1500 8.1689
    - 9.1750 8.7975
    - 9.2000 8.9756
    - 9.2250 8.7602
    - 9.2500 8.3064
    - 9.2750 7.6326
    - 9.3000 6.7906
    - 9.3250 5.8217
    - 9.3500 4.7811
    - 9.3750 3.7272
    - 9.4000 2.7209
    - 9.4250 1.8143
    - 9.4500 1.0605
    - 9.4750 0.5015
    - 9.5000 0.1597
    - 9.5250 0.0691
    - 9.5500 0.2169
    - 9.5750 0.6014
    - 9.6000 1.1993
    - 9.6250 1.9697
    - 9.6500 2.8775
    - 9.6750 3.8624
    - 9.7000 4.8708
    - 9.7250 5.8445
    - 9.7500 6.7314
    - 9.7750 7.4724
    - 9.8000 8.0357
    - 9.8250 8.4628
    - 9.8500 8.9904
    - 9.8750 8.8608
    - 9.9000 8.4688
    - 9.9250 7.8615
    - 9.9500 7.0656
    - 9.9750 6.1267
    - 10.0000 5.1002
    - 10.0250 4.0406
    - 10.0500 3.0085
    - 10.0750 2.0618
    - 10.1000 1.2536
    - 10.1250 0.6220
    - 10.1500 0.2155
    - 10.1750 0.0407
    - 10.2000 0.1137
    - 10.2250 0.4289
    - 10.2500 0.9597
    - 10.2750 1.6882
    - 10.3000 2.5597
    - 10.3250 3.5292
    - 10.3500 4.5403
    - 10.3750 5.5361
    - 10.4000 6.4558
    - 10.4250 7.2530
    - 10.4500 7.8785
    - 10.4750 8.2992
    - 10.5000 8.9891
    - 10.5250 8.9256
    - 10.5500 8.6164
    - 10.5750 8.0726
    - 10.6000 7.3276
    - 10.6250 6.4286
    - 10.6500 5.4180
    - 10.6750 4.3591
    - 10.7000 3.3090
    - 10.7250 2.3269
    - 10.7500 1.4630
    - 10.7750 0.7757
    - 10.8000 0.2904
    - 10.8250 0.0399
    - 10.8500 0.0371
    - 10.8750 0.2723
    - 10.9000 0.7466
    - 10.9250 1.4167
    - 10.9500 2.2505
    - 10.9750 3.1990
    - 11.0000 4.2062
    - 11.0250 5.2153
    - 11.0500 6.1697
    - 11.0750 7.0134
    - 11.1000 7.6982
    - 11.1250 8.1921
    - 11.1500 8.7381
    - 11.1750 8.9712
    - 11.2000 8.7406
    - 11.2250 8.2638
    - 11.2500 7.5809
    - 11.2750 6.7180
    - 11.3000 5.7349
    - 11.3250 4.6821
    - 11.3500 3.6196
    - 11.3750 2.6044
    - 11.4000 1.6994
    - 11.4250 0.9468
    - 11.4500 0.3925
    - 11.4750 0.0671
    - 11.5000 -0.0210
    - 11.5250 0.1485
    - 11.5500 0.5480
    - 11.5750 1.1614
    - 11.6000 1.9524
    - 11.6250 2.8711
    - 11.6500 3.8705
    - 11.6750 4.8890
    - 11.7000 5.8695
    - 11.7250 6.7556
    - 11.7500 7.5021
    - 11.7750 8.0548
    - 11.8000 8.4620
    - 11.8250 8.9904
    - 11.8500 8.8396
    - 11.8750 8.4414
    - 11.9000 7.8115
    - 11.9250 7.0005
    - 11.9500 6.0475
    - 11.9750 5.0068
    - 12.0000 3.9373
data: 07-wdf-colpitts.csv computed
colors:
  Vcc V: magenta
  LTspice V: blue
  WDF 64 tick V: red
notes:
  - text below: ○ is the WDF (64 ticks) value every 2 samples
```

![Graph](out/graph/07-convergence-feedback-and-line-resistance.en-4.svg)

- At 500 Ω, even at 256 ticks the amplitude is 1.3% short. The collector connects to a 1 Ω supply, 500 times different from the line resistance.
- Matched to neighbors, at 64 ticks the frequency matches to 0.01% and the swing to 0.3%.

### Matching to neighbors is not always better

Two circuits without positive feedback were also compared (maximum difference from the SPICE-style computation).

| Circuit | Ticks | 500 Ω | Matched to neighbors |
| --- | --- | --- | --- |
| Common-emitter amplifier | 32 | 25 mV | 0.43 mV |
| Common-emitter amplifier | 64 | 0.05 mV | 0.33 mV |
| Common-emitter amplifier | 256 | 0.00008 mV | 0.14 mV |
| Medium-wave AM radio (3000 samples) | 32 | 42 mV | 180 mV |
| Medium-wave AM radio (3000 samples) | 64 | 2.4 mV | 0.08 mV |

- In the common-emitter amplifier, the error drops fast at first, but an error of about 0.3 mV takes a long time to go away. Which pin's line does not match has not been examined.
- Changing the flat value alone is not enough. Lowering 500 Ω to 20 Ω makes the astable multivibrator match at 64 ticks, but
  the common-emitter amplifier was off by 5 V at 64 ticks.
- The default is left at 500 Ω. The matching rule is chosen with `match_transistor_links=True`.

### The computation used for checking stopped

`reference.py` (Newton's method on the whole circuit) stopped with "does not converge" on the Schmitt trigger and the astable multivibrator.
This is because the answer jumps far away in the sample where the output switches. LTspice gets through by making the step finer.
In the wave method, a transistor solves only against the lines of its own 3 pins, so it did not stop here. LTspice was used as the correct answer for these 2 circuits.

## Setting the line resistance from the shape of the circuit

### Circuits without loops: the same way as WDF

Until now, the line resistances of both pins of a part were `R / 2`. Allowing a different value per pin makes it possible to do the same as the "reflection-free port" of WDF.
Pick one net in the circuit as the root, and set each part as follows (`adapted_links` in `wavesim/links.py`).

- Line of the pin on the root side: `R` + (line resistance of the pin on the other side)
- Line of the pin on the other side: the parallel of the line resistances of the other parts hanging from the net beyond
- GND pin: no line (resistance 0)

Fig. 7-8 is an example with a chain of 2 resistors. The red text is the line resistance of each pin, set in order from the right end.

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. 7-8 Line resistance per pin, 2-resistor chain (root n1)
parts:
  Vs: sine 1,3 1,5
  Rs: resistor 1,2 3,2 50
  R0: resistor 5,2 7,2 1k
  R1: resistor 9,2 11,2 1k
  RL: resistor 13,2 13,5 1k
  G1: ground 1,5
wires:
  - 1,3 -- 1,2
  - 3,2 -- 5,2
  - 7,2 -- 9,2
  - 11,2 -- 13,2
  - 1,5 -- 13,5
notes:
  - text 4,1.5 small blue center: n1 (root)
  - text 8,1.5 small blue center: n2
  - text 12,1.5 small blue center: n3
  - text 3.4,2.7 small red center: 50 Ω
  - text 5,2.7 small red center: 3 kΩ
  - text 7,2.7 small red center: 2 kΩ
  - text 9,2.7 small red center: 2 kΩ
  - text 11,2.7 small red center: 1 kΩ
  - text 13.9,2.4 small red center: 1 kΩ
  - text 13.9,4.6 small red center: no line
style:
  pitch: 1.2
```

![Schematic](out/circuit/07-convergence-feedback-and-line-resistance.en-4.svg)

This way, a wave coming from the root side reflects neither at parts nor at nets, and reaches the end in one pass. A wave going from the end toward the root partly turns back on the way, but
the wave that turned back does not reflect again. So the error becomes exactly 0 in about twice the depth of the circuit in ticks.
It is set only by adding and paralleling neighboring resistances, without using a matrix of the whole circuit.

### Number of ticks

The number of ticks until within 24-bit precision. The root was placed at the net of the voltage source (output of `experiments/link_resistance.py`).

| Circuit | Number of parts | `R / 2` (until now) | Lines matched to the shape |
| --- | --- | --- | --- |
| Resistor chain, 4 resistors | 6 | 80 | 5 |
| Resistor chain, 16 resistors | 18 | 950 | 17 |
| Resistor chain, 64 resistors | 66 | 13874 | 65 |
| 10 Ω and 10 MΩ divider | 3 | 184 | 2 |
| 1 kΩ and 10 MΩ divider | 3 | 13 | 2 |
| RC ladder, 1 stage | 3 | 7 | 3 |
| RC ladder, 8 stages | 17 | 9 | 8 |
| RC ladder, 64 stages | 129 | 10 | 8 |
| LC low-pass | 7 | 7 | 5 |

Fig. 7-9 is the chain length against the number of ticks (both axes logarithmic). Fig. 7-10 is how the error shrinks in the chain of 16 resistors; with lines matched to the shape, the error becomes 0 at tick 17, when the wave reaches the end.

```graph
# Graph (tommie-fence graph fence)
title: Fig. 7-9 Chain length and ticks needed for 24-bit precision
lang: en
x: Chain length resistors log 4..64
y: Tick count ticks log 1..20000
lines:
  Until now ticks:
    - 4 80: 80
    - 16 950: 950
    - 64 13874: 13874
  Shape-matched lines ticks:
    - 4 5: 5
    - 16 17: 17
    - 64 65: 65
colors:
  Until now ticks: green
  Shape-matched lines ticks: red
notes:
  - text below: Until now is R / 2. Lines matched to the shape take "length + 1"
```

![Graph](out/graph/07-convergence-feedback-and-line-resistance.en-5.svg)

```graph
# Graph (tommie-fence graph fence)
title: Fig. 7-10 16-resistor chain — error vs number of ticks
lang: en
x: Ticks 0..40
y: Error V log 1e-12..1
lines:
  Until now V:
    - 1 9.384e-01
    - 2 8.798e-01
    - 3 8.211e-01
    - 4 7.625e-01
    - 5 7.327e-01
    - 6 7.029e-01
    - 7 6.741e-01
    - 8 6.551e-01
    - 9 6.361e-01
    - 10 6.170e-01
    - 11 5.979e-01
    - 12 5.819e-01
    - 13 5.687e-01
    - 14 5.555e-01
    - 15 5.426e-01
    - 16 5.297e-01
    - 17 5.173e-01
    - 18 5.050e-01
    - 19 4.933e-01
    - 20 4.832e-01
    - 21 4.737e-01
    - 22 4.646e-01
    - 23 4.554e-01
    - 24 4.466e-01
    - 25 4.378e-01
    - 26 4.293e-01
    - 27 4.209e-01
    - 28 4.128e-01
    - 29 4.047e-01
    - 30 3.969e-01
    - 31 3.892e-01
    - 32 3.818e-01
    - 33 3.744e-01
    - 34 3.677e-01
    - 35 3.614e-01
    - 36 3.551e-01
    - 37 3.490e-01
    - 38 3.429e-01
    - 39 3.370e-01
    - 40 3.311e-01
  Shape-matched lines V:
    - 1 9.384e-01
    - 2 8.798e-01
    - 3 8.211e-01
    - 4 7.625e-01
    - 5 7.038e-01
    - 6 6.452e-01
    - 7 5.865e-01
    - 8 5.279e-01
    - 9 4.692e-01
    - 10 4.106e-01
    - 11 3.519e-01
    - 12 2.933e-01
    - 13 2.346e-01
    - 14 1.760e-01
    - 15 1.173e-01
    - 16 5.865e-02
    - 17 1.000e-12
    - 18 1.000e-12
    - 19 1.000e-12
    - 20 1.000e-12
    - 21 1.000e-12
    - 22 1.000e-12
    - 23 1.000e-12
    - 24 1.000e-12
    - 25 1.000e-12
    - 26 1.000e-12
    - 27 1.000e-12
    - 28 1.000e-12
    - 29 1.000e-12
    - 30 1.000e-12
    - 31 1.000e-12
    - 32 1.000e-12
    - 33 1.000e-12
    - 34 1.000e-12
    - 35 1.000e-12
    - 36 1.000e-12
    - 37 1.000e-12
    - 38 1.000e-12
    - 39 1.000e-12
    - 40 1.000e-12
colors:
  Until now V: green
  Shape-matched lines V: red
notes:
  - mark 17
  - text below: 1 pV is the floor of the figure. With lines matched to the shape,\nthe error is 0 at tick 17
```

![Graph](out/graph/07-convergence-feedback-and-line-resistance.en-6.svg)

- The 2 shapes called "not suited" in [04-how-the-computation-works.en.md](04-how-the-computation-works.en.md) (circuits with only resistors in a long series, and circuits where parts of very different values connect at the same point)
  were both solved. A resistor chain takes "length + 1" ticks, and it cannot be faster than this (because a wave moves only one part per tick).
- The circuits that were already fast (RC ladder, LC low-pass) did not get slower.
- With the root at the opposite end, a resistor chain takes about twice the ticks (33 for 16 resistors). The root is best placed on the source side.
- The answers do not change. For the chain of 16 resistors and the LC low-pass, the difference from the SPICE-style computation was less than 1e-12 V.

### Circuits where it cannot be used

- **Circuits with loops** (bridge circuit, twin-T, parts in parallel): the direction to the root is not unique, so this method cannot be used (`adapted_links` raises an error).
  Loops through GND are not counted. The bridge circuit takes 10 ticks with `R / 2` as it is, so it is not a problem, but the twin-T (42 ticks) stays slow.
- **Diodes and transistors**: they have no part `R`, so they are not covered yet.

For circuits with loops, a numerical search for the line resistance of each pin was also tried (minimizing the error ratio after 16 ticks with scipy's Powell method; the code was not kept).

| Circuit | `R / 2` | Searched lines |
| --- | --- | --- |
| Bridge circuit | 10 | 9 |
| Ringing bridge circuit | 20 | 13 |
| Twin-T | 41 | 20 |

It is about 2 times faster, but the search depended on the starting values (for the chain of 16 resistors it stopped at 201 ticks, short of the 17 ticks of the lines matched to the shape).

### Rules tried and dropped

Four symmetric rules were tried that match each pin to "the resistance of the circuit seen from that pin". All of them were slower than `R / 2` on many circuits, and were not adopted.
A rule that sets only the GND pin lines to 0 also raised the bridge circuit from 10 ticks to 181 ticks. A reflection-free port can be made only once, at a net or at a part.
That is why the direction to the root has to be decided.

## What remains

- **Guarantee of convergence for transistors**: still no theory. 5 circuits were tried (common-emitter amplifier, medium-wave AM radio, the 3 positive-feedback circuits).
- **Line resistance for transistors and diodes**: the matching rule worked on the 3 positive-feedback circuits, but in the common-emitter amplifier an error of 0.3 mV remained for a long time. The likely reason is that the best value moves with the operating point (saturation, cutoff).
  The idea of changing it with the operating point has not been tried yet.
- **Line resistance for circuits with loops**: the numerical search stops at 2 times. A method corresponding to the R-type adaptor of WDF, splitting into a tree and handling the rest separately, has not been looked into.
- **A method with a separate resistance per direction**: a wave can have only one resistance per line, so a net can have only one reflection-free port.
  With messages that hold separate resistances for going and returning (corresponding to Gaussian belief propagation), circuits without loops could likely be solved in diameter ticks without choosing a root.
  It changes the method, so it has not been tried.
- **Integer model**: with line resistances that differ per pin, the part computation is no longer a 2-bit right shift, and needs multiplication. Resources and precision not yet checked.
- **Weakness of the computation used for checking**: `reference.py` stops on the Schmitt trigger and the astable multivibrator.
  This is because it lacks SPICE's tricks such as making the step finer or limiting the voltage change. Not fixed.
- **LTspice waveforms**: the CSVs of the 3 positive-feedback circuits were resampled at even intervals (192 kHz or 96 kHz) to keep the files small.

## References

1. [06-concerns-and-improvements.en.md](06-concerns-and-improvements.en.md) — the concerns and improvement ideas this record started from
2. [04-how-the-computation-works.en.md](04-how-the-computation-works.en.md) — the computation of waves, parts and nets, and the measured number of ticks
3. [03-relation-to-sim-and-prior-work.en.md](03-relation-to-sim-and-prior-work.en.md) — the convergence proof of SIM assumes the junctions are merged into one and matched so that no reflection occurs.
   The argument in this record keeps the junctions separate per net and uses only the fact that power does not grow
