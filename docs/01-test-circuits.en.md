# Test circuits

English translation of [01-検証に使った回路.md](01-検証に使った回路.md). The Japanese note is the original.

Schematics of the circuits used to check the answers of the reference model.
The part values are the same as in [wavesim/netlist.py](../wavesim/netlist.py), and the netlists given to LTspice are the same as in [spice/](../spice/).
The figure numbers follow the original memo (`26-WDFでFPGAリアルタイム回路エミュレータを作る構想.md`).
Fig. 09 and later are not in the original; they are circuits added in this repository. Their numbers follow the figures in [02-wdf-vs-spice-results.en.md](02-wdf-vs-spice-results.en.md).

Every circuit has a series resistor Rs = 50 Ω on the signal source Vs.
In the netlist, `Vs` (type `V`, value 50) is one part that combines this Vs and Rs.

| Fig. | Circuit | Definition | LTspice netlist | Input |
| --- | --- | --- | --- | --- |
| Fig. 01 | Bridge circuit | `BRIDGE` | [bridge.cir](../spice/bridge.cir) | A ramp from 0 V to 1 V over one sample at 48 kHz |
| Fig. 03 | Ringing bridge circuit | `RINGING_BRIDGE` | [ringing-bridge.cir](../spice/ringing-bridge.cir) | The same ramp |
| Fig. 05 | Diode detector | `DETECTOR` | [detector.cir](../spice/detector.cir) | 1 kHz sine wave, 2 V amplitude |
| Fig. A | RC ladder | `rc_ladder(sections)` | None | Only for measuring the number of ticks |
| Fig. B | Resistor chain | `resistor_chain(length)` | None | Only for measuring the number of ticks |
| Fig. 09 | LC low-pass filter (5th order) | `LC_LOWPASS_5` | [lc-lowpass-5.cir](../spice/lc-lowpass-5.cir) | The same ramp as Fig. 01 |
| Fig. 11 | Twin-T notch filter | `TWIN_T` | [twin-t.cir](../spice/twin-t.cir) | The same ramp |
| Fig. 13 | Diode clipper | `CLIPPER` | [clipper.cir](../spice/clipper.cir) | 1 kHz sine wave, 2 V amplitude |
| Fig. 15 | Voltage doubler rectifier | `DOUBLER` | [doubler.cir](../spice/doubler.cir) | 1 kHz sine wave, 2 V amplitude |
| Fig. 18 | Common-emitter amplifier (2SC1815) | `CE_AMPLIFIER` | [ce-amplifier.cir](../spice/ce-amplifier.cir) | 1 kHz sine wave of 50 mV amplitude, and a 9 V supply |
| Fig. 20 | Medium-wave AM radio (2SC1815 superheterodyne) | `SUPERHET` | [superhet.cir](../spice/superhet.cir) | 594 kHz AM wave, 1049 kHz local oscillator, 9 V supply (sampled at 20 MHz) |

## Circuits compared with LTspice

### Bridge circuit

L1 bridges nodes n2 and n3, so the circuit cannot be reduced to series and parallel combinations.

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. 01 Bridge circuit used for checking
parts:
  Vs: sine 1,4 1,6
  Rs: resistor 1,2 3,2 50
  R1: resistor 3,2 5,2 1k
  R2: resistor 3,5 5,5 2.2k
  L1: inductor 5,2 5,5 10m
  C2: capacitor 7,5 7,8 47n
  R3: resistor 9,5 9,8 4.7k
  C1: capacitor 11,2 11,8 100n
  G1: ground 1,8
wires:
  - 1,4 -- 1,2
  - 1,6 -- 1,8
  - 3,2 -- 3,5
  - 5,2 -- 11,2
  - 5,5 -- 9,5
  - 1,8 -- 11,8
notes:
  - text 3,1.6 small blue center: n1
  - text 8,1.6 small blue center: n2
  - text 8,4.6 small blue center: n3
style:
  pitch: 1.2
```

![Schematic](out/circuit/01-test-circuits.en-1.svg)

### Ringing bridge circuit

Same shape as Fig. 01. Only the values were changed, so that L1 and C2 ring at about 1.6 kHz.

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. 03 Bridge circuit with values changed so that it rings
parts:
  Vs: sine 1,4 1,6
  Rs: resistor 1,2 3,2 50
  R1: resistor 3,2 5,2 100
  R2: resistor 3,5 5,5 10k
  L1: inductor 5,2 5,5 100m
  C2: capacitor 7,5 7,8 100n
  R3: resistor 9,5 9,8 100k
  C1: capacitor 11,2 11,8 100n
  G1: ground 1,8
wires:
  - 1,4 -- 1,2
  - 1,6 -- 1,8
  - 3,2 -- 3,5
  - 5,2 -- 11,2
  - 5,5 -- 9,5
  - 1,8 -- 11,8
notes:
  - text 3,1.6 small blue center: n1
  - text 8,1.6 small blue center: n2
  - text 8,4.6 small blue center: n3
style:
  pitch: 1.2
```

![Schematic](out/circuit/01-test-circuits.en-2.svg)

### Diode detector

This corresponds to the detector stage of an AM radio. The diode model is `Is=1n N=1.8`.

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. 05 Diode detector
parts:
  Vs: sine 1,3 1,5
  Rs: resistor 1,2 3,2 50
  D1: diode 3,2 5,2
  C1: capacitor 7,2 7,5 100n
  R1: resistor 9,2 9,5 10k
  G1: ground 1,5
wires:
  - 1,3 -- 1,2
  - 5,2 -- 9,2
  - 1,5 -- 9,5
notes:
  - text 3,1.6 small blue center: n1
  - text 8,1.6 small blue center: out
style:
  pitch: 1.2
```

![Schematic](out/circuit/01-test-circuits.en-3.svg)

## Circuits for measuring the number of ticks

These are not compared with LTspice. The length of the circuit is varied to see how the number of ticks until the waves settle grows
([tests/test_convergence.py](../tests/test_convergence.py), [experiments/tick_count.py](../experiments/tick_count.py)).

### RC ladder

After the signal source, sections of a series 1 kΩ and a 100 nF to ground are lined up. The figure shows a 3-section example.

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. A RC ladder (3-section example)
parts:
  Vs: sine 1,3 1,5
  Rs: resistor 1,2 3,2 50
  R0: resistor 3,2 5,2 1k
  C0: capacitor 6,2 6,5 100n
  R1: resistor 7,2 9,2 1k
  C1: capacitor 10,2 10,5 100n
  R2: resistor 11,2 13,2 1k
  C2: capacitor 14,2 14,5 100n
  G1: ground 1,5
wires:
  - 1,3 -- 1,2
  - 5,2 -- 7,2
  - 9,2 -- 11,2
  - 13,2 -- 14,2
  - 1,5 -- 14,5
style:
  pitch: 1.2
```

![Schematic](out/circuit/01-test-circuits.en-4.svg)

### Resistor chain

After the signal source, series 1 kΩ resistors are connected, with a 1 kΩ load RL at the end. There is no part to ground along the way. The figure shows a 4-resistor example.

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. B Resistor chain (4-resistor example)
parts:
  Vs: sine 1,3 1,5
  Rs: resistor 1,2 3,2 50
  R0: resistor 3,2 5,2 1k
  R1: resistor 6,2 8,2 1k
  R2: resistor 9,2 11,2 1k
  R3: resistor 12,2 14,2 1k
  RL: resistor 15,2 15,5 1k
  G1: ground 1,5
wires:
  - 1,3 -- 1,2
  - 5,2 -- 6,2
  - 8,2 -- 9,2
  - 11,2 -- 12,2
  - 14,2 -- 15,2
  - 1,5 -- 15,5
style:
  pitch: 1.2
```

![Schematic](out/circuit/01-test-circuits.en-5.svg)

## Circuits added later

Added to try shapes that the original circuits do not have. These were also compared with LTspice
([02-wdf-vs-spice-results.en.md](02-wdf-vs-spice-results.en.md)).

### LC low-pass filter (5th order)

A Butterworth response with a 5 kHz cutoff frequency, terminated with 50 Ω at both ends. Neither of the two inductors goes to ground.

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. 09 LC low-pass filter (5th order, 5 kHz)
parts:
  Vs: sine 1,3 1,5
  Rs: resistor 1,2 3,2 50
  C1: capacitor 4,2 4,5 393n
  L2: inductor 5,2 7,2 2.58m
  C3: capacitor 8,2 8,5 1.27u
  L4: inductor 9,2 11,2 2.58m
  C5: capacitor 12,2 12,5 393n
  RL: resistor 14,2 14,5 50
  G1: ground 1,5
wires:
  - 1,3 -- 1,2
  - 3,2 -- 5,2
  - 7,2 -- 9,2
  - 11,2 -- 14,2
  - 1,5 -- 14,5
notes:
  - text 4,1.6 small blue center: n1
  - text 8,1.6 small blue center: n2
  - text 13,1.6 small blue center: out
style:
  pitch: 1.2
```

![Schematic](out/circuit/01-test-circuits.en-6.svg)

### Twin-T notch filter

A resistor path and a capacitor path run side by side between input and output, and join at the output. The notch frequency is 1.59 kHz.

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. 11 Twin-T notch filter (1.59 kHz)
parts:
  Vs: sine 1,4 1,6
  Rs: resistor 1,2 3,2 50
  R1: resistor 3,2 5,2 10k
  R2: resistor 7,2 9,2 10k
  C3: capacitor 6,2 6,4 20n
  G2: ground 6,4
  C1: capacitor 3,6 5,6 10n
  C2: capacitor 7,6 9,6 10n
  R3: resistor 6,6 6,8 5k
  RL: resistor 11,2 11,8 100k
  G1: ground 1,8
wires:
  - 1,4 -- 1,2
  - 1,6 -- 1,8
  - 3,2 -- 3,6
  - 5,2 -- 7,2
  - 5,6 -- 7,6
  - 9,2 -- 11,2
  - 9,2 -- 9,6
  - 1,8 -- 11,8
notes:
  - text 3,1.6 small blue center: n1
  - text 6,1.6 small blue center: a
  - text 6,5.6 small blue center: b
  - text 10,1.6 small blue center: out
style:
  pitch: 1.2
```

![Schematic](out/circuit/01-test-circuits.en-7.svg)

### Diode clipper

Two diodes facing opposite ways are connected to one net.

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. 13 Diode clipper
parts:
  Vs: sine 1,3 1,5
  Rs: resistor 1,2 3,2 50
  R1: resistor 3,2 5,2 1k
  D1: diode 6,2 6,5
  D2: diode 8,5 8,2
  C1: capacitor 10,2 10,5 47n
  G1: ground 1,5
wires:
  - 1,3 -- 1,2
  - 5,2 -- 10,2
  - 1,5 -- 10,5
notes:
  - text 3,1.6 small blue center: n1
  - text 9,1.6 small blue center: out
style:
  pitch: 1.2
```

![Schematic](out/circuit/01-test-circuits.en-8.svg)

### Voltage doubler rectifier

Neither pin of diode D2 goes to ground, and C1 sits in series with the input.

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. 15 Voltage doubler rectifier
parts:
  Vs: sine 1,3 1,5
  Rs: resistor 1,2 3,2 50
  C1: capacitor 3,2 5,2 1u
  D1: diode 6,5 6,2
  D2: diode 7,2 9,2
  C2: capacitor 10,2 10,5 470n
  RL: resistor 12,2 12,5 47k
  G1: ground 1,5
wires:
  - 1,3 -- 1,2
  - 5,2 -- 7,2
  - 9,2 -- 12,2
  - 1,5 -- 12,5
notes:
  - text 3,1.6 small blue center: n1
  - text 6,1.6 small blue center: a
  - text 11,1.6 small blue center: out
style:
  pitch: 1.2
```

![Schematic](out/circuit/01-test-circuits.en-9.svg)

### Common-emitter amplifier (2SC1815)

A voltage amplifier with one transistor. The transistor is a part with three pins, and its model is the DC part of the 2SC1815-GR
(`SC1815_GR` in [wavesim/bjt.py](../wavesim/bjt.py)). It has two sources: the input Vs and the supply Vcc.

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. 18 Common-emitter amplifier
parts:
  Vs: sine 1,5 1,7
  Rs: resistor 1,4 3,4 50
  C1: capacitor 3,4 5,4 100n
  R1: resistor 6,1 6,4 47k
  R2: resistor 6,4 6,8 10k
  Q1: npn 8,4 2SC1815
  R3: resistor 8,1 8,3 4.7k
  R4: resistor 8,5 8,6 100
  R5: resistor 8,6 8,8 1k
  C2: capacitor 10,6 10,8 2.2u
  Vcc: battery 12,1 12,8 9
  G1: ground 1,8
wires:
  - 1,5 -- 1,4
  - 1,7 -- 1,8
  - 5,4 -- 6,4
  - 6,4 -- Q1.B
  - Q1.C -- 8,3
  - Q1.E -- 8,5
  - 8,6 -- 10,6
  - 6,1 -- 12,1
  - 1,8 -- 12,8
notes:
  - text 8.6,2.6 small blue center: c
  - text 5.5,3.6 small blue center: b
  - text 3,4.4 small blue center: in
style:
  pitch: 1.2
```

![Schematic](out/circuit/01-test-circuits.en-10.svg)

### Medium-wave AM radio (2SC1815 superheterodyne)

It receives NHK Radio 1 in Tokyo (594 kHz). It joins the antenna tuned circuit, the Q1 mixer (the 1049 kHz local oscillator is fed into its base),
the tuned circuit of the 455 kHz IF, the Q2 IF amplifier, and the diode detector.
There are three sources: the antenna, the local oscillator and the supply Vcc. Unlike the other circuits, it is computed with a sample rate of 20 MHz.

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. 20 Medium-wave AM radio (two-2SC1815 superhet)
parts:
  Vant: sine 1,6 1,8
  Rsa: resistor 1,5 3,5 50
  L1: inductor 4,5 4,10 1u
  C1: capacitor 6,5 6,10 71.8n
  C2: capacitor 7,5 9,5 1n
  Vlo: sine 8,8 8,10
  Rsl: resistor 8,8 8,6 50
  C3: capacitor 8,6 10,6 1n
  R1: resistor 10,1 10,4 47k
  R2: resistor 10,6 10,10 10k
  Q1: npn 12,5 2SC1815
  R3: resistor 12,7 12,10 1k
  C4: capacitor 14,7 14,10 10n
  L2: inductor 12,1 12,4 100u
  C5: capacitor 15,1 15,4 1.22n
  R4: resistor 18,1 18,4 22k
  C6: capacitor 18,5 20,5 1n
  R5: resistor 21,1 21,5 47k
  R6: resistor 21,5 21,10 10k
  Q2: npn 23,5 2SC1815
  R7: resistor 23,7 23,10 100
  L3: inductor 23,1 23,4 100u
  C7: capacitor 26,1 26,4 1.22n
  R8: resistor 29,1 29,4 22k
  C8: capacitor 29,5 31,5 1n
  R9: resistor 32,5 32,10 100k
  D1: diode 32,5 34,5
  C9: capacitor 35,5 35,10 470p
  R10: resistor 38,5 38,10 100k
  Vcc: battery 40,1 40,10 9
  G1: ground 1,10
wires:
  - 1,6 -- 1,5
  - 1,8 -- 1,10
  - 3,5 -- 7,5
  - 9,5 -- 10,5
  - 10,4 -- 10,6
  - 10,5 -- Q1.B
  - Q1.C -- 12,4
  - Q1.E -- 12,7
  - 12,7 -- 14,7
  - 12,4 -- 18,4
  - 18,4 -- 18,5
  - 20,5 -- 21,5
  - 21,5 -- Q2.B
  - Q2.C -- 23,4
  - Q2.E -- 23,7
  - 23,4 -- 29,4
  - 29,4 -- 29,5
  - 31,5 -- 32,5
  - 34,5 -- 38,5
  - 10,1 -- 40,1
  - 1,10 -- 40,10
notes:
  - text 5,4.6 small blue center: ant
  - text 16.5,4.6 small blue center: c1
  - text 27.5,4.6 small blue center: c2
  - text 36.5,4.6 small blue center: out
  - text 5,10.8 small blue center: tuned to 594 kHz
  - text 8.5,11.6 small blue center: local oscillator 1049 kHz
  - text 15,10.8 small blue center: mixer (tuned to IF 455 kHz)
  - text 26,10.8 small blue center: IF amplifier (tuned to 455 kHz)
  - text 35,10.8 small blue center: detector
style:
  pitch: 1
```

![Schematic](out/circuit/01-test-circuits.en-11.svg)
