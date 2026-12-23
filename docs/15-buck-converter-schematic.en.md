# Buck converter schematic

English translation of [15-降圧コンバーターの回路図.md](15-降圧コンバーターの回路図.md). The Japanese note is the original.

Created: 2026-12-23

Schematic of a buck converter that makes about 5 V from 12 V. Only the figure exists so far; the circuit has not been run with this method.

## Conclusion

- The circuit switches a P-channel MOSFET on and off at 10 kHz and smooths the result with an inductor and a capacitor to give about 5 V (Fig. 1).
- The part values are provisional. They have not been checked on a real circuit.
- **Neither the reference model nor the FPGA can run it as it is.** There is no MOSFET model, and 12 V is outside the range of the waves in the integer model (±8 V).

## Schematic

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. 1 Buck converter (12 V to about 5 V, 10 kHz)
parts:
  V1: vsource 1,2 1,5 12V
  M1: pmos 3,2 r270
  V2: square 3,3 3,5 10kHz
  D1: schottky 5,5 5,2 1N5819
  L1: inductor 5,2 7,2 1mH
  C1: ecap 7,2 7,5 100uF
  R1: resistor 9,2 9,5 10
  OUT: port 10,2 out
  G1: ground 5,5
wires:
  - 1,2 -- M1.S
  - M1.D -- 5,2
  - M1.G -- 3,3
  - 7,2 -- 9,2 -- 10,2
  - 1,5 -- 3,5 -- 5,5 -- 7,5 -- 9,5
style:
  pitch: 1.6
```

![Schematic](out/circuit/15-buck-converter-schematic.en.svg)

Table 1 Role and provisional value of each part

| Part | Role | Value |
| --- | --- | --- |
| V1 | Input supply | 12 V |
| M1 | Switch (P-channel MOSFET) | Part number not chosen |
| V2 | Square wave that drives the gate of M1 | 0 V and 12 V, 10 kHz, at 0 V for 42.5% of the time |
| D1 | Diode that carries the current while M1 is off | 1N5819 |
| L1 | Inductor that smooths the current | 1 mH |
| C1 | Capacitor that smooths the output voltage | 100 µF |
| R1 | Load | 10 Ω |

## Estimate of the output voltage

The source of M1 is connected to 12 V, so M1 is on while the gate is at 0 V. The fraction of time it is on, `D`, is 0.425.

If the voltage drops of M1 and D1 are taken as 0, the output is `D × 12 V` = 5.1 V.
If the forward voltage of D1 is taken as 0.3 V, the input side of the inductor is at −0.3 V while M1 is off, so the output is about 4.9 V:

```text
Vout = 0.425 × 12 V − 0.575 × 0.3 V = 4.93 V
```

The current in the 10 Ω load is about 0.49 A, and the ripple of the inductor current is `(12 V − 4.93 V) × 42.5 µs / 1 mH` = about 0.30 A.
Half of the ripple (0.15 A) is smaller than the load current, so the inductor current never stops and the equation above applies.
The resistance of M1 and the switching losses are not included.

## What is missing to run it with this method

- **A MOSFET model.** The only part models are the voltage source, resistor, capacitor, inductor, diode and NPN transistor ([wavesim/netlist.py](../wavesim/netlist.py)).
- **Voltage range.** The waves in the integer model reach only ±8 V, so a 12 V supply does not fit as it is (sections 2.4 and 5 of the [README](../README.md)).
- **Time step.** At 48 kHz, one switching period (100 µs) is only 4.8 samples. The on time of 42.5 µs is about 2 samples, which is too coarse.
