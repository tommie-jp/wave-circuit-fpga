# How the computation works

English translation of [04-計算方法.md](04-計算方法.md). The Japanese note is the original.

This note explains how this project computes a circuit, with equations and a small example.
The matching code is [wavesim/float_sim.py](../wavesim/float_sim.py) (floating point) and [wavesim/fixed_sim.py](../wavesim/fixed_sim.py) (integer).
How it relates to existing methods is in [03-relation-to-sim-and-prior-work.en.md](03-relation-to-sim-and-prior-work.en.md).

## Key points

- There are only two kinds of things that compute: **parts** (2 pins) and **nets** (connection points). Each looks only at the waves that arrive on its own lines.
- Parts and nets are joined by **lines**, and **waves** travel back and forth on the lines. A wave is one number that combines a voltage and a current.
- In **one tick**, every part computes once, then every net computes once. There is no equation for the whole circuit anywhere.
- After a few to a few tens of ticks, the waves settle. The settled waves satisfy Kirchhoff's laws and the equation of every part at once.
- Once they settle, C and L advance their state by one step. All of this is **one sample** (20.83 µs at 48 kHz).

## The players

| Thing | Values it holds | What it looks at | What it outputs |
| --- | --- | --- | --- |
| Part | Its own equation (resistance, state, and so on) and the resistance of its 2 lines | Waves `a` that arrived at its 2 pins | Waves `b` it sends back from its 2 pins |
| Net | A weight (constant) for each connected line | Waves `b` that arrived from all connected lines | Waves `a` it sends back to each line |
| Line | Resistance `z` | — | — |

- A line joins one pin of a part to one net. There are as many lines as pins.
- The line resistance `z` is a value for the computation, not a part of the circuit. The settled answer does not depend on `z` (only how fast it settles changes).
- Ground is treated as a net whose voltage is fixed at 0.

## Waves

Let `v` be the voltage on a line, `i` the current flowing from the net into the part, and `z` the line resistance. The two waves are:

```text
a = (v + z·i) / 2     wave from the net to the part
b = (v − z·i) / 2     wave from the part to the net
```

Conversely, the voltage and current follow from the waves.

```text
v = a + b
i = (a − b) / z
```

Seen from the side that receives wave `a`, the far end of the line looks like "a source of voltage `2a` with a resistance `z` in series"
(because it can be rewritten as `v = 2a − z·i`). Parts and nets both compute using only this view.

## Computing a part

### Part model

Every part is represented as "a voltage source `e` in series with a resistance `R`". The voltage `v` across the part and the current `i` flowing from the + pin to the − pin are related by `v = e + R·i`.

| Part | `R` | `e` |
| --- | --- | --- |
| Voltage source (with series resistance) | Series resistance | Input voltage |
| Resistor | Resistance | 0 |
| Capacitor | `Δt / 2C` | State `s` |
| Inductor | `2L / Δt` | `−s` |
| Diode | (Cannot be written in this form; see below) | — |

`Δt` is the length of one sample. The `R` and `e` of capacitors and inductors come from the trapezoidal rule (see below). `e` does not change during one sample.

### One computation

Suppose wave `a₊` arrives at the + pin of a part and wave `a₋` at the − pin. The line resistances are `z₊` and `z₋`.

Looking out from the part, the + side looks like a voltage `2a₊` with resistance `z₊`, and the − side like a voltage `2a₋` with resistance `z₋`.
Together they form a single loop, so one application of Ohm's law gives the current.

```text
i = (2a₊ − 2a₋ − e) / (R + z₊ + z₋)
```

The pin voltages and the waves sent back are:

```text
v₊ = 2a₊ − z₊·i        b₊ = v₊ − a₊
v₋ = 2a₋ + z₋·i        b₋ = v₋ − a₋
```

A part uses only its own `R` and `e`, the resistances of its 2 lines, and the 2 waves that arrived.

### Choosing the line resistance

The line resistance is set to half of the part's `R` (`z₊ = z₋ = R / 2`). Then `R + z₊ + z₋ = 2R`, so

```text
z·i = (2a₊ − 2a₋ − e) / 4
```

and the part's computation needs only additions, subtractions and a 2-bit right shift. No multiplier is needed.
This value also settled fastest (see the table below). A diode has no `R`, so its line resistance is fixed at 500 Ω.

## Computing a net

Suppose N lines connect to a net, and wave `bⱼ` arrives from line `j`. The line resistance is `zⱼ`.

Seen from the net, line `j` looks like a voltage `2bⱼ` with resistance `zⱼ`. N of these are connected in parallel at one point, so the net voltage `V` is their average weighted by the reciprocal of the resistance.

```text
V = Σ wⱼ·2bⱼ        wⱼ = (1/zⱼ) / Σ (1/zₖ)
```

The wave sent back to each line is `aⱼ = V − bⱼ`.

- The weights `wⱼ` are constants once the circuit is fixed. A net's computation is one multiplication by a constant per line, plus additions.
- Ground has `V = 0`, so the wave it sends back is `aⱼ = −bⱼ`.

## One tick and one sample

```text
For each sample:
    set e of each part from the input voltage and the state of C and L
    repeat for the chosen number of ticks:
        every part computes waves b from the waves a that have arrived   (can run in parallel)
        every net computes voltage V and waves a from the waves b        (can run in parallel)
    C and L advance their state
    output the voltage V of the nets of interest
```

- Parts do not depend on each other, and neither do nets, so they can be computed at the same time. On an FPGA, each part and each net becomes one small circuit.
- The waves carry over to the next sample. Starting from the previous sample's answer, they settle in few ticks.
- The checks used 32 ticks per sample.

## Why the settled answer is correct

When the waves stop changing from tick to tick, the following three hold at the same time.

1. **All pins connected to one net are at the same voltage.** The net returns `aⱼ = V − bⱼ`, so on every line `vⱼ = aⱼ + bⱼ = V`.
2. **The currents flowing into a net sum to 0 (Kirchhoff's current law).** Rewriting the equation for `V` gives `Σ (2bⱼ − V) / zⱼ = 0`.
   Since `2bⱼ − V = bⱼ − aⱼ = −zⱼ·iⱼ`, `Σ iⱼ = 0`.
3. **Every part satisfies its own equation.** The part's computation chooses the current so that `v₊ − v₋ = e + R·i` holds.

These three are exactly the conditions for solving the circuit. So the voltages and currents read from the settled waves match the answer of solving the equations of the whole circuit.
In fact, the difference from a computation that solves the equations of the whole circuit with the same trapezoidal rule ([wavesim/reference.py](../wavesim/reference.py)) was 1e-12 V or less at 32 ticks
([02-wdf-vs-spice-results.en.md](02-wdf-vs-spice-results.en.md)).

## The state of C and L

The capacitor equation `i = C·dv/dt` is advanced by one sample with the trapezoidal rule.

```text
v[n] = v[n−1] + (Δt / 2C)·(i[n] + i[n−1])
     = (v[n−1] + R·i[n−1]) + R·i[n]        R = Δt / 2C
```

The value in parentheses was fixed by the previous sample; call it the state `s`. In the current sample `v = s + R·i`, that is, a voltage source `s` in series with a resistance `R`.

Advancing the inductor equation `v = L·di/dt` the same way gives `v = −s + R·i` (`R = 2L / Δt`). The state is defined the same way, `s = v + R·i`.

At the end of the sample, the next state is made from the settled `v` and `i`.

```text
s ← v + R·i
```

When the line resistance is `R / 2`, this can be written with the arrived waves alone (`s ← 2a₊ − 2a₋`). Updating the state needs no multiplication either.

## Diodes

A diode cannot be written in the form `v = e + R·i`, so only the "choose the current" step of the part computation is replaced.

Looking out from the part, it sees a voltage `E = 2a₊ − 2a₋` in series with a resistance `Z = z₊ + z₋`. The diode's voltage and current are at the intersection of these two equations.

```text
v = E − Z·i                      the view outward (a straight line)
i = Is·(exp(v / (n·Vt)) − 1)     the diode equation (a curve)
```

The intersection can be written with the Wright ω function (the `w` that satisfies `w + ln w = x`).

```text
k = Z·Is / (n·Vt)
y = (E + Z·Is) / (n·Vt)
v = n·Vt·(y − ω(y + ln k))
i = (E − v) / Z
```

- A diode knows only its own `Is` and `n`, the line resistances, and the waves that arrived. Nothing changes in the computation of the other parts and nets.
- However many nonlinear parts there are, each only solves its own single equation.
- The integer model still handles only linear parts.

## Example: a circuit with two resistors

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. 01 The example circuit
parts:
  Vs: vsource 1,3 1,5 1
  Rs: resistor 1,2 3,2 50
  R0: resistor 4,2 6,2 1k
  RL: resistor 7,2 7,5 1k
  G1: ground 1,5
wires:
  - 1,3 -- 1,2
  - 3,2 -- 4,2
  - 6,2 -- 7,2
  - 1,5 -- 7,5
notes:
  - text 3.5,1.6 small blue center: n1
  - text 6.5,1.6 small blue center: n2
style:
  pitch: 1.2
```

![Schematic](out/circuit/04-how-the-computation-works.en.svg)

There are 3 parts (the voltage source combining Vs and Rs, R0, and RL) and the nets n1 and n2. The line resistances are 25 Ω for the voltage source and 500 Ω for R0 and RL.
From the divider calculation, the correct answer is n1 = 2000/2050 = 0.9756 V, n2 = 1000/2050 = 0.4878 V.

### Following the first tick by hand

All waves start at 0.

- **Voltage source**: `i = (0 − 0 − 1) / (50 + 25 + 25) = −10 mA`. The wave sent back from the + pin is `b = 0 − 25 × (−0.01) = 0.25`.
- **R0 and RL**: the arrived waves are 0 and `e` is 0 too, so the current is 0 and the waves sent back are 0.
- **Net n1**: 2 lines (25 Ω from the voltage source and 500 Ω from R0). The weights are 0.9524 and 0.0476.
  `V = 0.9524 × 2 × 0.25 + 0.0476 × 0 = 0.4762 V`. The waves sent back are `0.4762 − 0.25 = 0.2262` to the voltage source and `0.4762 − 0 = 0.4762` to R0.
- **Net n2**: the arrived waves are 0, so the voltage is 0.

In the first tick, the wave from the voltage source reaches only as far as n1. n2 starts to move from the second tick.

### Voltage at each tick

| tick | n1 | n2 |
| --- | --- | --- |
| 1 | 0.476190 V | 0.000000 V |
| 2 | 0.952381 V | 0.238095 V |
| 3 | 0.963719 V | 0.476190 V |
| 4 | 0.975057 V | 0.481859 V |
| 5 | 0.975327 V | 0.487528 V |
| 6 | 0.975597 V | 0.487663 V |
| 8 | 0.975609 V | 0.487802 V |
| 10 | 0.975610 V | 0.487805 V |

```graph
# Graph (tommie-fence graph fence)
title: Fig. 02 The waves settling in the example circuit
lang: en
x: Ticks 0..10
y: Voltage V 0..1.2
lines:
  n1 V:
    - 0 0
    - 1 0.476190
    - 2 0.952381
    - 3 0.963719
    - 4 0.975057
    - 5 0.975327
    - 6 0.975597
    - 7 0.975603
    - 8 0.975609
    - 9 0.975610
    - 10 0.975610
  n2 V:
    - 0 0
    - 1 0
    - 2 0.238095
    - 3 0.476190
    - 4 0.481859
    - 5 0.487528
    - 6 0.487663
    - 7 0.487798
    - 8 0.487802
    - 9 0.487805
    - 10 0.487805
notes:
  - level 0.9756V
  - level 0.4878V
  - text below: Dashed lines are the correct values from the divider calculation
```

![Graph](out/graph/04-how-the-computation-works.en.svg)

In 10 ticks, the values settle to the correct ones to 6 digits.

## Number of ticks

The number of ticks, starting the waves from 0, until the net voltages are within 24-bit precision (relative error 2⁻²⁴)
(output of `experiments/tick_count.py`).

| Circuit | Parts | Ticks | Error factor per tick |
| --- | --- | --- | --- |
| Bridge circuit | 7 | 10 | 0.16 |
| Ringing bridge circuit | 7 | 20 | 0.41 |
| RC ladder, 1 section | 3 | 7 | 0.06 |
| RC ladder, 64 sections | 129 | 10 | 0.17 |
| 128 resistors on one net | 129 | 2 | — |
| Resistor chain, 4 resistors | 6 | 80 | 0.81 |
| Resistor chain, 16 resistors | 18 | 950 | 0.98 |
| Resistor chain, 64 resistors | 66 | 13874 | 0.999 |

- **The number of parts does not decide the number of ticks.** An RC ladder takes about 10 ticks with 1 section or with 64.
  This is because the capacitors along the way almost fix the local voltage by their own state.
- **Circuits with a long series chain and no parts to ground are slow.** Making a resistor chain 4 times longer multiplies the number of ticks by about 12 to 15 (roughly the square of the length).
  This is because the voltages are not fixed until the waves travel back and forth from end to end many times.
- **Parts with very different values on the same net are slow.** A divider of 10 Ω and 10 MΩ takes 184 ticks; 1 kΩ and 10 MΩ takes 13 ticks.

The number of ticks for the bridge circuit with different line resistances:

| Line resistance (relative to the part's `R`) | Ticks |
| --- | --- |
| 0.1× | 97 |
| 0.25× | 37 |
| 0.5× | 10 |
| 1× | 31 |
| 2× | 66 |

0.5× (half) is the fastest.

## Computing in integers

To check the form that goes onto the FPGA, there is a model that computes the same structure in integers only (linear parts only).

| Value | Format |
| --- | --- |
| Waves and state | Signed 24 bits. 1 V = 2²⁰ |
| Net weights | Unsigned 17-bit fraction (fits an 18 × 18-bit multiplier) |

- Parts: additions, subtractions and a 2-bit right shift.
- Nets: one multiplication by a constant per line, additions, and a right shift.
- Rounding is round-half-up by default.
- Accuracy is measured with `experiments/fixed_point.py`. Computing the bridge circuit with 24-bit words, the largest difference from floating point was 1.6e-5 V.

## Strengths and weaknesses

The numbers are values measured in this note and in [02-wdf-vs-spice-results.en.md](02-wdf-vs-spice-results.en.md).
Where it says "estimate", the value was only derived from the equations and not measured.

### Strengths

| Strength | Basis |
| --- | --- |
| No matrix for the whole circuit | Parts and nets compute using only the waves on their own lines. There is no matrix inverse, and no step that splits the circuit into a tree (the SPQR tree of WDF) |
| The schematic maps over directly | The parts and nets of the netlist become the units of computation as they are. A bridge circuit, which cannot be reduced to series and parallel combinations, was solved by the same procedure |
| Everything can be computed at the same time | Within one tick, parts do not depend on each other, and neither do nets. On an FPGA, each part and each net becomes one small circuit |
| Each computation is light | A part needs only additions, subtractions and a 2-bit right shift (when the line resistance is `R / 2`). A net needs one multiplication by a constant per line |
| It can compute in integers | With 24-bit words, the largest error is 1.6e-5 V for the bridge circuit and 2.2e-4 V for the ringing bridge circuit |
| The answer is the answer of the same equations as SPICE | The settled result matches the answer of solving the equations of the whole circuit with the trapezoidal rule (difference 1e-12 V or less). The line resistance changes only how fast it settles, not the answer |
| Any number of nonlinear parts can be placed | A diode solves only its own single equation, and nothing changes for the other parts and nets. No Newton's method over the whole circuit is needed |
| For some circuits, the number of ticks barely grows with more parts | With capacitors along the way, an RC ladder takes 7 ticks with 1 section and still 10 ticks with 64 sections (129 parts). 128 resistors on one net take 2 ticks |
| Changing a part value touches only a small area (estimate) | When a part value changes, only that part's `R` and the weights of the nets on either side change. The whole circuit does not need to be rebuilt |

### Weaknesses

| Weakness | Basis |
| --- | --- |
| Even linear circuits need iteration | Methods that solve the equations of the whole circuit directly (SPICE, SIM) solve a linear circuit in one pass, but this method takes 8 to 32 ticks. The tick rate needed is "sample rate × number of ticks": at 48 kHz and 32 ticks, 1.54 M ticks/s |
| The number of ticks varies widely with the shape of the circuit | For a long series chain with no parts to ground, it grows roughly as the square of the length (resistor chain: 80 ticks with 4 resistors, 950 with 16, 13874 with 64). It also grows when parts with very different values share a net (184 ticks for a divider of 10 Ω and 10 MΩ) |
| Too few ticks show up as a lag | Running a 4-resistor chain at 8 ticks, the output of the first sample falls 92 mV short and catches up over several samples. On an FPGA the number of ticks is fixed in advance, so each circuit has to be checked for whether it is enough |
| No convergence guarantee | The existing method with a convergence proof (SIM) assumes the whole circuit is gathered into one junction and the port resistances are matched so that no reflections occur. That does not apply directly to this method ([03-relation-to-sim-and-prior-work.en.md](03-relation-to-sim-and-prior-work.en.md)). So far it has only been confirmed to settle on the circuits tried |
| The best line resistance depends on the circuit | For the bridge circuit, 0.5× the part's `R` is fastest (10 ticks), 0.1× takes 97 ticks and 2× takes 66 ticks. The diode lines are hard-coded to 500 Ω |
| Fixed time step | SPICE uses finer steps where things change fast, but this method keeps the one-sample step. At the corner where the diode starts to conduct, a difference of 9.5 mV appeared (under 1 mV when raised to 192 kHz) |
| High-frequency oscillations run slightly slow | Because of the trapezoidal rule, a 1.6 kHz oscillation at 48 kHz is in theory 0.36% low in frequency. The same happens when SPICE runs with the same fixed step |
| Resources grow in proportion to circuit size (estimate) | Waves are held per pin, and each net does one multiplication per connected pin. Memory and multipliers are needed in proportion to the number of parts and pins |
| Few kinds of parts so far | Parts are only 2-pin voltage sources, R, C, L and diodes. Transistors and op amps (3 pins or more) do not have part models yet |
| No ideal voltage sources | A part's `R` must be greater than 0. Voltage sources get a series resistance (50 Ω in the checks) |
| The integer model covers only linear parts so far | How to compute the diode (the Wright ω function) in integers, and how many resources it needs, is not decided yet |

### Summary

- It suits audio-band circuits with capacitors and inductors along the way. The number of ticks stays around 10 to 20 regardless of the number of parts, and they are easy to lay out on an FPGA.
- It does not suit circuits with a long series chain of resistors only, or circuits where parts with very different values meet at the same point. The number of ticks rises sharply.
- Before practical use, two things remain: pinning down the convergence conditions in theory, and building models of parts with 3 or more pins.

## Mapping to the code

| Description | Code |
| --- | --- |
| Part `R` (trapezoidal rule) | `port_resistance` ([wavesim/netlist.py](../wavesim/netlist.py)) |
| Line resistances and net weights | `WaveNetwork.__init__` |
| `e` of each part | `WaveNetwork.sources` |
| Part and net computation (one tick) | `WaveNetwork.tick` |
| State update | `WaveNetwork.next_state` |
| The loop for one sample | `simulate` |
| Diode intersection | `DiodeModel.current_on_line` ([wavesim/diode.py](../wavesim/diode.py)) |
| One tick in integers | `_tick` ([wavesim/fixed_sim.py](../wavesim/fixed_sim.py)) |
| Measuring the number of ticks | `ticks_needed` ([wavesim/convergence.py](../wavesim/convergence.py)) |
