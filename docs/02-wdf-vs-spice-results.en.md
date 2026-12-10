# WDF and SPICE simulation results

English translation of [02-WDFとSPICEのシミュレーション結果.md](02-WDFとSPICEのシミュレーション結果.md). The Japanese note is the original.

A record of the transient responses of WDF (the reference model that links parts by waves, [wavesim/float_sim.py](../wavesim/float_sim.py)) and
SPICE (LTspice), overlaid, with the same input given to the same circuit. The circuits are Fig. 01, Fig. 03 and Fig. 05 of [01-test-circuits.en.md](01-test-circuits.en.md), the circuits for counting ticks (Fig. A and Fig. B),
and 6 circuits added later (Fig. 09, Fig. 11, Fig. 13, Fig. 15, Fig. 18 and Fig. 20). Fig. 18 and Fig. 20 use the 2SC1815 transistor.

"WDF" in this note is not the textbook WDF itself (which walks a tree of adaptors once and does not iterate).
It uses the same waves and trapezoidal rule as WDF, but builds no tree: the parts and nets, connected as in the schematic, repeat ticks until the waves settle.

## Conclusion

WDF (parts and nets exchange waves and repeat ticks until the waves settle) gives the same answer as LTspice in all 11 circuits tried.
The difference from LTspice comes from the coarseness of the 48 kHz sample step, not from an error in the method.
Each time the reference computation, solved with the same trapezoidal rule, is run with a step twice as fine, the difference from LTspice shrinks to about 1/4.

Whether it is practical depends on how fast the circuit is.

- At the planned 48 kHz and 32 ticks per sample, the 7 audio-band circuits (passive circuits, diodes, and an amplifier with the 2SC1815 transistor)
  stay within 1% of the signal swing of LTspice, and are practical.
- 3 circuits (the LC low-pass, the twin-T and the voltage doubler rectifier) exceed 1% at 32 ticks and 48 kHz. Doubling the number of ticks or the sample rate brings them within it.
  The number of ticks needed depends on the shape of the circuit, so it has to be measured in advance for each circuit.
- A high-frequency circuit such as a medium-wave AM radio computes correctly, but running it in real time needs 1.28 G ticks/s, which is outside the current plan.
  The capacitances and transit time of the transistor are not in the model yet either, so at high frequency it does not match the real thing (the detector output comes out about 8 times too large).

Two things are not checked yet.

- The transistor runs Newton's method at every tick. Can that fit into one tick on the FPGA?
- The fixed-point integer model ([wavesim/fixed_sim.py](../wavesim/fixed_sim.py)) has only linear parts, and cannot handle diodes and transistors yet.

### Difference from LTspice for each circuit

In 9 of the 10 circuits up to the diodes, the WDF waveform at 32 ticks per sample lies on the LTspice waveform. The difference is about 30 mV at most,
and around 10 mV in most of them. Only the voltage doubler rectifier is not enough at 32 ticks; at 64 ticks the difference falls below 10 mV.
The 2 circuits that add the transistor (2SC1815) as a part with 3 pins were run at 64 ticks.
The common-emitter amplifier differs from LTspice by 2.2 mV. The medium-wave AM radio (superheterodyne) uses a 20 MHz sample, and
lies on the reference computation solved with the same trapezoidal rule within 2.4 mV. The 74 mV difference from LTspice comes from the coarseness of the 20 MHz step.

| Circuit | Voltage watched | Max difference | Time of max difference | Source of the difference |
| --- | --- | --- | --- | --- |
| Bridge circuit | n2 | 2.9 mV | 0.021 ms (sample 1) | Coarseness of following the rise with the 48 kHz step |
| Ringing bridge circuit | n3 | 10.4 mV | 0.79 ms | A slight shift in the period of the oscillation |
| Diode detector circuit | out | 9.5 mV | 1.10 ms | Coarseness at the corner where the diode starts to conduct |
| RC ladder (3 stages) | out | 0.6 mV | 0.042 ms (sample 2) | Coarseness of following the rise with the 48 kHz step |
| Resistor chain (4 resistors) | out | 0.6 mV | 0.021 ms (sample 1) | At 32 ticks the waves do not fully settle |
| LC low-pass filter (5th order) | out | 12.9 mV | 0.146 ms | Coarseness of following a 5 kHz oscillation with the 48 kHz step |
| Twin-T notch filter | out | 29.1 mV | 0.021 ms (sample 1) | Coarseness of following the fast motion right after the step with the 48 kHz step |
| Diode clipper | out | 6.8 mV | 0.083 ms | Coarseness at the corner where the diode starts to conduct |
| Voltage doubler rectifier | out | 31.3 mV (9.7 mV at 64 ticks) | 4.25 ms | At 32 ticks the waves do not fully settle |
| Common-emitter amplifier | c | 2.2 mV (64 ticks) | 1.00 ms | Coarseness of the 48 kHz step. At 32 ticks, 25 mV in the first sample after power-on |
| Medium-wave AM radio (20 MHz) | out | 74 mV (64 ticks) | 0.30 ms | Coarseness of following the 1049 kHz local oscillator and the 455 kHz IF with the 20 MHz step |

- Apart from the resistor chain and the voltage doubler rectifier, the differences come from WDF advancing by the trapezoidal rule once per 48 kHz sample.
  They are not errors of the wave exchange itself.
- For the resistor chain and the voltage doubler rectifier, the number of ticks sets the difference. If the resistor chain is cut to 8 ticks, its output rises a few samples late (Fig. 08).
  At 32 ticks, the output of the voltage doubler rectifier falls a little short at each charge (Fig. 17).
- Compared with the computation that solves the equations of the whole circuit with the same trapezoidal rule ([wavesim/reference.py](../wavesim/reference.py)), WDF
  differs by 1e-12 V or less for the 2 bridge circuits, the RC ladder and the LC low-pass, by less than 1e-5 V for the detector and the clipper,
  by 5e-6 V for the twin-T, 6e-4 V for the resistor chain, and 3.7e-2 V for the voltage doubler rectifier (all at 32 ticks).
  The 2 transistor circuits are at 64 ticks: 5.3e-5 V for the common-emitter amplifier and 2.4e-3 V for the medium-wave AM radio.
- The transistor model is only the DC part of the 2SC1815-GR, without capacitances and transit time. At the amplifier's 1 kHz this does not matter, but
  in the medium-wave AM radio the transit time `Tf` matters, and LTspice with the full card gives a detector output about 1/8 as large ("Omitted capacitances and transit time").
- The twin-T, where 2 paths meet at the output, takes 42 ticks to reach 24-bit precision. 32 ticks makes no difference to the gap from LTspice, but
  8 ticks gives a difference of 112 mV.
- The numbers correspond to the output of `experiments/compare_ltspice.py` and the tolerances in [tests/test_ltspice.py](../tests/test_ltspice.py).

### Is it correct, and is it practical, compared with LTspice

The verdict is split in two.

- **Correct**: WDF lies on the reference computation that solves the equations of the whole circuit with the same trapezoidal rule,
  and the difference between that reference computation and LTspice shrinks when the step is made finer. If the difference shrinks, the remaining difference is the coarseness of the sample step, not an error in the method.
- **Practical**: in the way this repository aims to use the FPGA (48 kHz and 32 ticks per sample, in real time),
  the difference from LTspice stays within 1% of the signal swing.
  ○ is practical, △ is practical with a condition (more ticks or a higher sample rate), × is not practical in the current plan.

| Circuit | Difference from LTspice (relative to swing) | Reference computation vs LTspice (48 → 96 → 192 kHz) | Correct | Practical |
| --- | --- | --- | --- | --- |
| Bridge circuit | 2.9 mV (0.34%) | 2.9 → 0.73 → 0.18 mV | Correct | ○ |
| Ringing bridge circuit | 10.4 mV (0.63%) | 10.4 → 2.6 → 0.63 mV | Correct | ○ |
| Diode detector circuit | 9.5 mV (0.67%) | 9.5 → 3.3 → 0.80 mV | Correct | ○ |
| RC ladder (3 stages) | 0.6 mV (0.06%) | 0.62 → 0.15 → 0.04 mV | Correct | ○ |
| Resistor chain (4 resistors) | 0.6 mV (0.33%) | 0 mV (independent of the step) | Correct | ○ (late at 8 ticks) |
| LC low-pass filter (5th order) | 12.9 mV (2.3%) | 12.9 → 3.3 → 0.80 mV | Correct | △ 0.6% at 96 kHz |
| Twin-T notch filter | 29.1 mV (3.5%) | 29.0 → 6.8 → 1.6 mV | Correct | △ Exceeds 1% only for a few samples right after the step |
| Diode clipper | 6.8 mV (0.52%) | 6.8 → 3.1 → 0.82 mV | Correct | ○ |
| Voltage doubler rectifier | 31.3 mV (1.2%), 9.7 mV (0.37%) at 64 ticks | 10.5 → 2.6 → 0.65 mV | Correct at 64 ticks | △ Needs 64 ticks |
| Common-emitter amplifier | 2.2 mV (0.08%) at 64 ticks | 2.2 → 0.56 → 0.15 mV | Correct | ○ Even at 32 ticks, 2.5 mV except in the first sample after power-on |
| Medium-wave AM radio (20 MHz) | 74 mV at 64 ticks (5.4% of the 1.37 V audio swing) | 74 → 17 → 3.5 mV (20 → 40 → 80 MHz) | Correct | × Real time needs 1.28 G ticks/s. No transistor capacitances |

- "Difference from LTspice" is WDF at 32 ticks unless stated otherwise. The swing is the difference between the maximum and minimum of the LTspice waveform over the whole computed time (for the common-emitter amplifier, the 2.93 V swing of c from 4 ms on).
- Each time the step is made twice as fine, the difference between the reference computation and LTspice becomes about 1/4. The error of the trapezoidal rule is proportional to the square of the step, so
  this rate of shrinking agrees with the estimate that "the difference is the coarseness of the step". The error of WDF itself (the difference from the reference computation) is smaller than this in every circuit, except the voltage doubler rectifier at 32 ticks (37 mV).
- So in all 11 circuits, WDF does a correct computation that heads to the same answer as LTspice (the voltage doubler rectifier at 64 ticks).
  The ones that do not stay within 1% at 32 ticks and 48 kHz are 3: the LC low-pass oscillating at 5 kHz, the twin-T right after the step,
  and the slow-settling voltage doubler rectifier. All of them fit if the ticks or the sample rate are raised.
- The medium-wave AM radio is correct as a computation, but not practical as a real-time computation on the FPGA.
  Also, since the capacitances and transit time of the 2SC1815 were left out, the detector output is about 8 times that of LTspice with the full card.
  It stays an offline computation that checks the behavior of selecting a station, mixing and detecting.

## Computation conditions

| | WDF | LTspice |
| --- | --- | --- |
| Time step | One sample at 48 kHz (20.83 µs). 20 MHz (50 ns) for the medium-wave AM radio only | Variable. At most 1 µs (0.5 µs for the 3 circuits with diodes and the common-emitter amplifier, 5 ns for the medium-wave AM radio) |
| Inside one sample | 32 ticks (8 ticks also for the twin-T, 64 ticks also for the voltage doubler rectifier). 64 ticks for the 2 transistor circuits | — |
| Integration method | Trapezoidal rule | LTspice default |
| Line resistance of the pins | 1/2 of the equivalent resistance of the part. 500 Ω for diodes and transistors | — |
| Diode | Shockley equation with `Is` = 1 nA, `n` = 1.8 | `.model DX D(Is=1n N=1.8)` |
| Transistor | Gummel-Poon equations of the DC part of the 2SC1815-GR (`Is` = 2.04 fA, `Bf` = 300, `Br` = 3.377, `Vaf` = 100 V, `Ikf` = 0.2 A) | `.model 2SC1815 NPN(Is=2.04E-15 Bf=300 Br=3.377 Vaf=100 Ikf=200m)` |

- The inputs are the same in both. The step rises in a straight line from 0 V to 1 V over one sample (20.83 µs).
  For the sine waves, LTspice was given the waveform that joins the 48 kHz samples with straight lines (PWL).
  For the medium-wave AM radio only, LTspice was given the same formula as a behavioral source (B source), and WDF was given that formula sampled at 20 MHz.
- The supply Vcc of the 2 transistor circuits is also a voltage source, with 1 Ω in series in LTspice. It rises from 0 V to 9 V over one sample for the amplifier and over 50 µs for the radio.
- The LTspice waveforms are the CSV files in [data/ltspice/](../data/ltspice/). The netlists are in [spice/](../spice/).
- In the graphs, the blue line is LTspice, the red ○ is WDF (every sample), and the ochre line is the input Vs.

## Bridge circuit

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. 01 The bridge circuit used for the tests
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

![Schematic](out/circuit/02-wdf-vs-spice-results.en-1.svg)

The input is a 1 V step. The quantity watched is the voltage of n2 (across C1).

```graph
# Graph (tommie-fence graph fence)
title: Fig. 02 Bridge circuit, transient response (n2 voltage)
lang: en
x: Time ms 0..1
y: Voltage V 0..1.2
lines:
  Vs (input) V:
    - 0 0
    - 0.02083 1
    - 1 1
  LTspice V:
    - 0.00000 0.0000
    - 0.00521 0.0060
    - 0.01042 0.0235
    - 0.01562 0.0520
    - 0.02083 0.0909
    - 0.02604 0.1338
    - 0.03125 0.1744
    - 0.03646 0.2127
    - 0.04167 0.2490
    - 0.04688 0.2831
    - 0.05208 0.3151
    - 0.05729 0.3451
    - 0.06250 0.3733
    - 0.06771 0.3997
    - 0.07292 0.4244
    - 0.07812 0.4477
    - 0.08333 0.4695
    - 0.08854 0.4902
    - 0.09375 0.5097
    - 0.09896 0.5283
    - 0.10417 0.5459
    - 0.10938 0.5628
    - 0.11458 0.5789
    - 0.11979 0.5944
    - 0.12500 0.6091
    - 0.13021 0.6233
    - 0.13542 0.6367
    - 0.14062 0.6495
    - 0.14583 0.6617
    - 0.15104 0.6731
    - 0.15625 0.6839
    - 0.16146 0.6940
    - 0.16667 0.7035
    - 0.17188 0.7123
    - 0.17708 0.7205
    - 0.18229 0.7282
    - 0.18750 0.7354
    - 0.19271 0.7420
    - 0.19792 0.7483
    - 0.20312 0.7543
    - 0.20833 0.7599
    - 0.21354 0.7652
    - 0.21875 0.7704
    - 0.22396 0.7753
    - 0.22917 0.7801
    - 0.23438 0.7846
    - 0.23958 0.7890
    - 0.24479 0.7933
    - 0.25000 0.7973
    - 0.25521 0.8012
    - 0.26042 0.8049
    - 0.26562 0.8083
    - 0.27083 0.8116
    - 0.27604 0.8146
    - 0.28125 0.8174
    - 0.28646 0.8200
    - 0.29167 0.8223
    - 0.29688 0.8245
    - 0.30208 0.8266
    - 0.30729 0.8285
    - 0.31250 0.8303
    - 0.31771 0.8319
    - 0.32292 0.8335
    - 0.32812 0.8351
    - 0.33333 0.8365
    - 0.33854 0.8380
    - 0.34375 0.8394
    - 0.34896 0.8408
    - 0.35417 0.8421
    - 0.35938 0.8434
    - 0.36458 0.8446
    - 0.36979 0.8458
    - 0.37500 0.8469
    - 0.38021 0.8480
    - 0.38542 0.8490
    - 0.39062 0.8499
    - 0.39583 0.8507
    - 0.40104 0.8514
    - 0.40625 0.8521
    - 0.41146 0.8527
    - 0.41667 0.8533
    - 0.42188 0.8538
    - 0.42708 0.8543
    - 0.43229 0.8548
    - 0.43750 0.8552
    - 0.44271 0.8557
    - 0.44792 0.8561
    - 0.45312 0.8565
    - 0.45833 0.8569
    - 0.46354 0.8573
    - 0.46875 0.8578
    - 0.47396 0.8582
    - 0.47917 0.8586
    - 0.48438 0.8589
    - 0.48958 0.8593
    - 0.49479 0.8596
    - 0.50000 0.8599
    - 0.50521 0.8602
    - 0.51042 0.8604
    - 0.51562 0.8606
    - 0.52083 0.8608
    - 0.52604 0.8610
    - 0.53125 0.8611
    - 0.53646 0.8613
    - 0.54167 0.8614
    - 0.54688 0.8615
    - 0.55208 0.8616
    - 0.55729 0.8618
    - 0.56250 0.8619
    - 0.56771 0.8620
    - 0.57292 0.8621
    - 0.57812 0.8623
    - 0.58333 0.8624
    - 0.58854 0.8625
    - 0.59375 0.8627
    - 0.59896 0.8628
    - 0.60417 0.8629
    - 0.60938 0.8630
    - 0.61458 0.8631
    - 0.61979 0.8632
    - 0.62500 0.8632
    - 0.63021 0.8633
    - 0.63542 0.8633
    - 0.64062 0.8634
    - 0.64583 0.8634
    - 0.65104 0.8635
    - 0.65625 0.8635
    - 0.66146 0.8635
    - 0.66667 0.8635
    - 0.67188 0.8636
    - 0.67708 0.8636
    - 0.68229 0.8637
    - 0.68750 0.8637
    - 0.69271 0.8637
    - 0.69792 0.8638
    - 0.70312 0.8638
    - 0.70833 0.8639
    - 0.71354 0.8639
    - 0.71875 0.8639
    - 0.72396 0.8640
    - 0.72917 0.8640
    - 0.73438 0.8640
    - 0.73958 0.8641
    - 0.74479 0.8641
    - 0.75000 0.8641
    - 0.75521 0.8641
    - 0.76042 0.8641
    - 0.76562 0.8641
    - 0.77083 0.8641
    - 0.77604 0.8641
    - 0.78125 0.8641
    - 0.78646 0.8641
    - 0.79167 0.8641
    - 0.79688 0.8641
    - 0.80208 0.8642
    - 0.80729 0.8642
    - 0.81250 0.8642
    - 0.81771 0.8642
    - 0.82292 0.8642
    - 0.82812 0.8642
    - 0.83333 0.8642
    - 0.83854 0.8643
    - 0.84375 0.8643
    - 0.84896 0.8643
    - 0.85417 0.8643
    - 0.85938 0.8643
    - 0.86458 0.8643
    - 0.86979 0.8643
    - 0.87500 0.8643
    - 0.88021 0.8643
    - 0.88542 0.8643
    - 0.89062 0.8643
    - 0.89583 0.8643
    - 0.90104 0.8643
    - 0.90625 0.8643
    - 0.91146 0.8643
    - 0.91667 0.8643
    - 0.92188 0.8643
    - 0.92708 0.8643
    - 0.93229 0.8643
    - 0.93750 0.8643
    - 0.94271 0.8643
    - 0.94792 0.8643
    - 0.95312 0.8643
    - 0.95833 0.8643
    - 0.96354 0.8643
    - 0.96875 0.8643
    - 0.97396 0.8643
    - 0.97917 0.8643
    - 0.98438 0.8643
    - 0.98958 0.8643
    - 0.99479 0.8643
    - 1.00000 0.8643
data: 02-wdf-bridge.csv computed
colors:
  LTspice V: blue
  WDF V: red
notes:
  - mark 0.25
  - mark 0.5
  - text below: ○ is the WDF value at every sample (48 kHz)
```

![Graph](out/graph/02-wdf-vs-spice-results.en-1.svg)

| Time | LTspice | WDF |
| --- | --- | --- |
| 0.25 ms | 0.7973 V | 0.7969 V |
| 0.5 ms | 0.8599 V | 0.8595 V |
| 1 ms | 0.8643 V | 0.8643 V |
| 3 ms | 0.8644 V | 0.8644 V |

- The largest difference is 2.9 mV, in the first sample right after the rise. From 0.5 ms on the difference is less than 0.5 mV.
- Both settle to 0.8644 V.

Verdict: correct and practical (○). The only difference is 2.9 mV in the first sample (0.34% of the swing), and it shrinks to 0.18 mV in the reference computation with a step 4 times as fine.

## Ringing bridge circuit

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. 03 The bridge circuit with values changed so it rings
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

![Schematic](out/circuit/02-wdf-vs-spice-results.en-2.svg)

The input is the same 1 V step. The quantity watched is the voltage of n3 (across C2). L1 and C2 oscillate at about 1.6 kHz.

```graph
# Graph (tommie-fence graph fence)
title: Fig. 04 Ringing bridge, transient response (n3 voltage)
lang: en
x: Time ms 0..2.5
y: Voltage V 0..2
lines:
  Vs (input) V:
    - 0 0
    - 0.02083 1
    - 2.5 1
  LTspice V:
    - 0.00000 0.0000
    - 0.01042 0.0020
    - 0.02083 0.0099
    - 0.03125 0.0253
    - 0.04167 0.0485
    - 0.05208 0.0804
    - 0.06250 0.1208
    - 0.07292 0.1695
    - 0.08333 0.2259
    - 0.09375 0.2892
    - 0.10417 0.3586
    - 0.11458 0.4331
    - 0.12500 0.5118
    - 0.13542 0.5938
    - 0.14583 0.6781
    - 0.15625 0.7636
    - 0.16667 0.8495
    - 0.17708 0.9346
    - 0.18750 1.0182
    - 0.19792 1.0993
    - 0.20833 1.1772
    - 0.21875 1.2510
    - 0.22917 1.3200
    - 0.23958 1.3837
    - 0.25000 1.4414
    - 0.26042 1.4926
    - 0.27083 1.5371
    - 0.28125 1.5744
    - 0.29167 1.6044
    - 0.30208 1.6269
    - 0.31250 1.6419
    - 0.32292 1.6495
    - 0.33333 1.6496
    - 0.34375 1.6426
    - 0.35417 1.6286
    - 0.36458 1.6081
    - 0.37500 1.5814
    - 0.38542 1.5491
    - 0.39583 1.5115
    - 0.40625 1.4693
    - 0.41667 1.4230
    - 0.42708 1.3733
    - 0.43750 1.3208
    - 0.44792 1.2662
    - 0.45833 1.2100
    - 0.46875 1.1531
    - 0.47917 1.0960
    - 0.48958 1.0393
    - 0.50000 0.9837
    - 0.51042 0.9297
    - 0.52083 0.8780
    - 0.53125 0.8290
    - 0.54167 0.7831
    - 0.55208 0.7409
    - 0.56250 0.7026
    - 0.57292 0.6686
    - 0.58333 0.6391
    - 0.59375 0.6144
    - 0.60417 0.5946
    - 0.61458 0.5798
    - 0.62500 0.5699
    - 0.63542 0.5651
    - 0.64583 0.5652
    - 0.65625 0.5700
    - 0.66667 0.5794
    - 0.67708 0.5932
    - 0.68750 0.6111
    - 0.69792 0.6327
    - 0.70833 0.6578
    - 0.71875 0.6860
    - 0.72917 0.7169
    - 0.73958 0.7501
    - 0.75000 0.7851
    - 0.76042 0.8215
    - 0.77083 0.8589
    - 0.78125 0.8968
    - 0.79167 0.9348
    - 0.80208 0.9725
    - 0.81250 1.0095
    - 0.82292 1.0454
    - 0.83333 1.0798
    - 0.84375 1.1124
    - 0.85417 1.1428
    - 0.86458 1.1709
    - 0.87500 1.1963
    - 0.88542 1.2188
    - 0.89583 1.2383
    - 0.90625 1.2547
    - 0.91667 1.2678
    - 0.92708 1.2775
    - 0.93750 1.2840
    - 0.94792 1.2871
    - 0.95833 1.2869
    - 0.96875 1.2836
    - 0.97917 1.2773
    - 0.98958 1.2680
    - 1.00000 1.2560
    - 1.01042 1.2415
    - 1.02083 1.2247
    - 1.03125 1.2059
    - 1.04167 1.1853
    - 1.05208 1.1632
    - 1.06250 1.1399
    - 1.07292 1.1156
    - 1.08333 1.0907
    - 1.09375 1.0654
    - 1.10417 1.0401
    - 1.11458 1.0150
    - 1.12500 0.9904
    - 1.13542 0.9666
    - 1.14583 0.9437
    - 1.15625 0.9221
    - 1.16667 0.9018
    - 1.17708 0.8832
    - 1.18750 0.8664
    - 1.19792 0.8514
    - 1.20833 0.8385
    - 1.21875 0.8277
    - 1.22917 0.8190
    - 1.23958 0.8126
    - 1.25000 0.8084
    - 1.26042 0.8064
    - 1.27083 0.8065
    - 1.28125 0.8088
    - 1.29167 0.8131
    - 1.30208 0.8193
    - 1.31250 0.8274
    - 1.32292 0.8371
    - 1.33333 0.8483
    - 1.34375 0.8609
    - 1.35417 0.8746
    - 1.36458 0.8894
    - 1.37500 0.9049
    - 1.38542 0.9211
    - 1.39583 0.9377
    - 1.40625 0.9545
    - 1.41667 0.9713
    - 1.42708 0.9880
    - 1.43750 1.0044
    - 1.44792 1.0203
    - 1.45833 1.0355
    - 1.46875 1.0498
    - 1.47917 1.0633
    - 1.48958 1.0756
    - 1.50000 1.0868
    - 1.51042 1.0967
    - 1.52083 1.1053
    - 1.53125 1.1124
    - 1.54167 1.1181
    - 1.55208 1.1224
    - 1.56250 1.1251
    - 1.57292 1.1264
    - 1.58333 1.1263
    - 1.59375 1.1247
    - 1.60417 1.1218
    - 1.61458 1.1176
    - 1.62500 1.1123
    - 1.63542 1.1058
    - 1.64583 1.0983
    - 1.65625 1.0899
    - 1.66667 1.0807
    - 1.67708 1.0709
    - 1.68750 1.0605
    - 1.69792 1.0497
    - 1.70833 1.0387
    - 1.71875 1.0275
    - 1.72917 1.0163
    - 1.73958 1.0051
    - 1.75000 0.9943
    - 1.76042 0.9837
    - 1.77083 0.9736
    - 1.78125 0.9641
    - 1.79167 0.9551
    - 1.80208 0.9469
    - 1.81250 0.9395
    - 1.82292 0.9329
    - 1.83333 0.9273
    - 1.84375 0.9225
    - 1.85417 0.9188
    - 1.86458 0.9160
    - 1.87500 0.9142
    - 1.88542 0.9133
    - 1.89583 0.9135
    - 1.90625 0.9145
    - 1.91667 0.9165
    - 1.92708 0.9193
    - 1.93750 0.9229
    - 1.94792 0.9273
    - 1.95833 0.9323
    - 1.96875 0.9379
    - 1.97917 0.9440
    - 1.98958 0.9506
    - 2.00000 0.9575
    - 2.01042 0.9647
    - 2.02083 0.9720
    - 2.03125 0.9795
    - 2.04167 0.9869
    - 2.05208 0.9943
    - 2.06250 1.0016
    - 2.07292 1.0086
    - 2.08333 1.0153
    - 2.09375 1.0216
    - 2.10417 1.0276
    - 2.11458 1.0330
    - 2.12500 1.0379
    - 2.13542 1.0423
    - 2.14583 1.0460
    - 2.15625 1.0492
    - 2.16667 1.0517
    - 2.17708 1.0535
    - 2.18750 1.0547
    - 2.19792 1.0552
    - 2.20833 1.0551
    - 2.21875 1.0544
    - 2.22917 1.0531
    - 2.23958 1.0512
    - 2.25000 1.0488
    - 2.26042 1.0459
    - 2.27083 1.0425
    - 2.28125 1.0388
    - 2.29167 1.0347
    - 2.30208 1.0303
    - 2.31250 1.0257
    - 2.32292 1.0209
    - 2.33333 1.0160
    - 2.34375 1.0110
    - 2.35417 1.0061
    - 2.36458 1.0011
    - 2.37500 0.9963
    - 2.38542 0.9917
    - 2.39583 0.9872
    - 2.40625 0.9830
    - 2.41667 0.9790
    - 2.42708 0.9754
    - 2.43750 0.9722
    - 2.44792 0.9693
    - 2.45833 0.9668
    - 2.46875 0.9647
    - 2.47917 0.9631
    - 2.48958 0.9619
    - 2.50000 0.9611
data: 02-wdf-ringing-bridge.csv computed
colors:
  LTspice V: blue
  WDF V: red
notes:
  - mark 1
  - mark 2
  - text below: ○ is the WDF value at every sample (48 kHz)
```

![Graph](out/graph/02-wdf-vs-spice-results.en-2.svg)

| Time | LTspice | WDF |
| --- | --- | --- |
| 0.333 ms (first peak) | 1.6496 V | 1.6496 V |
| 1 ms | 1.2560 V | 1.2619 V |
| 2 ms | 0.9575 V | 0.9521 V |
| 4 ms | 1.0020 V | 1.0016 V |

- The height and decay of the peaks match. The largest difference is 10.4 mV (0.79 ms), 0.6% of the first peak of 1.65 V.
- The difference shows up as a sideways shift, not in the height of the wave. The WDF oscillation is slightly slower.
  The trapezoidal rule makes higher frequencies look lower. For a 1.6 kHz oscillation at 48 kHz, theory says 0.36% lower.
  The frequency counted from the times of crossing 1 V upward was 0.3% lower in WDF than in LTspice.
- The difference from the reference computation solved with the same trapezoidal rule is 7.6e-13 V. The shift comes from the coarseness of the step, not from the method.

Verdict: correct and practical (○). The difference is 0.63% of the swing and shows up as a shift in the period. It shrinks to 0.63 mV in the reference computation with a step 4 times as fine.

## Diode detector circuit

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. 05 Diode detector circuit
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

![Schematic](out/circuit/02-wdf-vs-spice-results.en-3.svg)

The input is a 1 kHz sine wave of amplitude 2 V. The quantity watched is the voltage of out (across C1).

```graph
# Graph (tommie-fence graph fence)
title: Fig. 06 Diode detector, transient response (out voltage)
lang: en
x: Time ms 0..3
y: Voltage V -2..2
lines:
  Vs (input) V: 2*sin(2*pi*x)
  LTspice V:
    - 0.00000 0.0000
    - 0.01042 0.0000
    - 0.02083 0.0000
    - 0.03125 0.0002
    - 0.04167 0.0024
    - 0.05208 0.0225
    - 0.06250 0.0877
    - 0.07292 0.1859
    - 0.08333 0.2960
    - 0.09375 0.4069
    - 0.10417 0.5157
    - 0.11458 0.6196
    - 0.12500 0.7192
    - 0.13542 0.8127
    - 0.14583 0.9009
    - 0.15625 0.9822
    - 0.16667 1.0576
    - 0.17708 1.1255
    - 0.18750 1.1870
    - 0.19792 1.2407
    - 0.20833 1.2876
    - 0.21875 1.3266
    - 0.22917 1.3586
    - 0.23958 1.3830
    - 0.25000 1.4005
    - 0.26042 1.4111
    - 0.27083 1.4156
    - 0.28125 1.4144
    - 0.29167 1.4086
    - 0.30208 1.3994
    - 0.31250 1.3876
    - 0.32292 1.3745
    - 0.33333 1.3608
    - 0.34375 1.3468
    - 0.35417 1.3329
    - 0.36458 1.3191
    - 0.37500 1.3055
    - 0.38542 1.2919
    - 0.39583 1.2786
    - 0.40625 1.2653
    - 0.41667 1.2522
    - 0.42708 1.2392
    - 0.43750 1.2264
    - 0.44792 1.2137
    - 0.45833 1.2011
    - 0.46875 1.1886
    - 0.47917 1.1763
    - 0.48958 1.1641
    - 0.50000 1.1521
    - 0.51042 1.1401
    - 0.52083 1.1283
    - 0.53125 1.1166
    - 0.54167 1.1051
    - 0.55208 1.0936
    - 0.56250 1.0823
    - 0.57292 1.0711
    - 0.58333 1.0600
    - 0.59375 1.0490
    - 0.60417 1.0381
    - 0.61458 1.0273
    - 0.62500 1.0167
    - 0.63542 1.0062
    - 0.64583 0.9957
    - 0.65625 0.9854
    - 0.66667 0.9752
    - 0.67708 0.9651
    - 0.68750 0.9551
    - 0.69792 0.9452
    - 0.70833 0.9354
    - 0.71875 0.9257
    - 0.72917 0.9161
    - 0.73958 0.9066
    - 0.75000 0.8972
    - 0.76042 0.8879
    - 0.77083 0.8787
    - 0.78125 0.8696
    - 0.79167 0.8606
    - 0.80208 0.8517
    - 0.81250 0.8429
    - 0.82292 0.8341
    - 0.83333 0.8255
    - 0.84375 0.8169
    - 0.85417 0.8085
    - 0.86458 0.8001
    - 0.87500 0.7918
    - 0.88542 0.7836
    - 0.89583 0.7755
    - 0.90625 0.7674
    - 0.91667 0.7595
    - 0.92708 0.7516
    - 0.93750 0.7438
    - 0.94792 0.7361
    - 0.95833 0.7285
    - 0.96875 0.7209
    - 0.97917 0.7135
    - 0.98958 0.7061
    - 1.00000 0.6988
    - 1.01042 0.6915
    - 1.02083 0.6844
    - 1.03125 0.6773
    - 1.04167 0.6702
    - 1.05208 0.6633
    - 1.06250 0.6564
    - 1.07292 0.6496
    - 1.08333 0.6430
    - 1.09375 0.6373
    - 1.10417 0.6398
    - 1.11458 0.6719
    - 1.12500 0.7383
    - 1.13542 0.8194
    - 1.14583 0.9033
    - 1.15625 0.9831
    - 1.16667 1.0579
    - 1.17708 1.1257
    - 1.18750 1.1870
    - 1.19792 1.2407
    - 1.20833 1.2876
    - 1.21875 1.3266
    - 1.22917 1.3586
    - 1.23958 1.3830
    - 1.25000 1.4005
    - 1.26042 1.4111
    - 1.27083 1.4156
    - 1.28125 1.4144
    - 1.29167 1.4086
    - 1.30208 1.3994
    - 1.31250 1.3876
    - 1.32292 1.3745
    - 1.33333 1.3608
    - 1.34375 1.3468
    - 1.35417 1.3329
    - 1.36458 1.3191
    - 1.37500 1.3055
    - 1.38542 1.2919
    - 1.39583 1.2786
    - 1.40625 1.2653
    - 1.41667 1.2522
    - 1.42708 1.2392
    - 1.43750 1.2264
    - 1.44792 1.2137
    - 1.45833 1.2011
    - 1.46875 1.1886
    - 1.47917 1.1763
    - 1.48958 1.1641
    - 1.50000 1.1521
    - 1.51042 1.1401
    - 1.52083 1.1283
    - 1.53125 1.1166
    - 1.54167 1.1051
    - 1.55208 1.0936
    - 1.56250 1.0823
    - 1.57292 1.0711
    - 1.58333 1.0600
    - 1.59375 1.0490
    - 1.60417 1.0381
    - 1.61458 1.0273
    - 1.62500 1.0167
    - 1.63542 1.0062
    - 1.64583 0.9957
    - 1.65625 0.9854
    - 1.66667 0.9752
    - 1.67708 0.9651
    - 1.68750 0.9551
    - 1.69792 0.9452
    - 1.70833 0.9354
    - 1.71875 0.9257
    - 1.72917 0.9161
    - 1.73958 0.9066
    - 1.75000 0.8972
    - 1.76042 0.8879
    - 1.77083 0.8787
    - 1.78125 0.8696
    - 1.79167 0.8606
    - 1.80208 0.8517
    - 1.81250 0.8429
    - 1.82292 0.8341
    - 1.83333 0.8255
    - 1.84375 0.8169
    - 1.85417 0.8085
    - 1.86458 0.8001
    - 1.87500 0.7918
    - 1.88542 0.7836
    - 1.89583 0.7755
    - 1.90625 0.7674
    - 1.91667 0.7595
    - 1.92708 0.7516
    - 1.93750 0.7438
    - 1.94792 0.7361
    - 1.95833 0.7285
    - 1.96875 0.7209
    - 1.97917 0.7135
    - 1.98958 0.7061
    - 2.00000 0.6988
    - 2.01042 0.6915
    - 2.02083 0.6844
    - 2.03125 0.6773
    - 2.04167 0.6702
    - 2.05208 0.6633
    - 2.06250 0.6564
    - 2.07292 0.6496
    - 2.08333 0.6430
    - 2.09375 0.6373
    - 2.10417 0.6398
    - 2.11458 0.6719
    - 2.12500 0.7383
    - 2.13542 0.8194
    - 2.14583 0.9033
    - 2.15625 0.9831
    - 2.16667 1.0579
    - 2.17708 1.1257
    - 2.18750 1.1870
    - 2.19792 1.2407
    - 2.20833 1.2876
    - 2.21875 1.3266
    - 2.22917 1.3586
    - 2.23958 1.3830
    - 2.25000 1.4005
    - 2.26042 1.4111
    - 2.27083 1.4156
    - 2.28125 1.4144
    - 2.29167 1.4086
    - 2.30208 1.3994
    - 2.31250 1.3876
    - 2.32292 1.3745
    - 2.33333 1.3608
    - 2.34375 1.3468
    - 2.35417 1.3329
    - 2.36458 1.3191
    - 2.37500 1.3055
    - 2.38542 1.2919
    - 2.39583 1.2786
    - 2.40625 1.2653
    - 2.41667 1.2522
    - 2.42708 1.2392
    - 2.43750 1.2264
    - 2.44792 1.2137
    - 2.45833 1.2011
    - 2.46875 1.1886
    - 2.47917 1.1763
    - 2.48958 1.1641
    - 2.50000 1.1521
    - 2.51042 1.1401
    - 2.52083 1.1283
    - 2.53125 1.1166
    - 2.54167 1.1051
    - 2.55208 1.0936
    - 2.56250 1.0823
    - 2.57292 1.0711
    - 2.58333 1.0600
    - 2.59375 1.0490
    - 2.60417 1.0381
    - 2.61458 1.0273
    - 2.62500 1.0167
    - 2.63542 1.0062
    - 2.64583 0.9957
    - 2.65625 0.9854
    - 2.66667 0.9752
    - 2.67708 0.9651
    - 2.68750 0.9551
    - 2.69792 0.9452
    - 2.70833 0.9354
    - 2.71875 0.9257
    - 2.72917 0.9161
    - 2.73958 0.9066
    - 2.75000 0.8972
    - 2.76042 0.8879
    - 2.77083 0.8787
    - 2.78125 0.8696
    - 2.79167 0.8606
    - 2.80208 0.8517
    - 2.81250 0.8429
    - 2.82292 0.8341
    - 2.83333 0.8255
    - 2.84375 0.8169
    - 2.85417 0.8085
    - 2.86458 0.8001
    - 2.87500 0.7918
    - 2.88542 0.7836
    - 2.89583 0.7755
    - 2.90625 0.7674
    - 2.91667 0.7595
    - 2.92708 0.7516
    - 2.93750 0.7438
    - 2.94792 0.7361
    - 2.95833 0.7285
    - 2.96875 0.7209
    - 2.97917 0.7135
    - 2.98958 0.7061
    - 3.00000 0.6988
data: 02-wdf-detector.csv computed
colors:
  LTspice V: blue
  WDF V: red
notes:
  - mark 0.25
  - mark 1.25
  - text below: ○ is the WDF value at every sample (48 kHz)
```

![Graph](out/graph/02-wdf-vs-spice-results.en-3.svg)

| Time | LTspice | WDF |
| --- | --- | --- |
| 0.25 ms | 1.4005 V | 1.4034 V |
| 0.5 ms | 1.1521 V | 1.1557 V |
| 1 ms | 0.6988 V | 0.7010 V |
| 3 ms | 0.6988 V | 0.7010 V |

- From the second period on, the same waveform repeats. The peak is LTspice 1.4156 V and WDF 1.4187 V; the trough is LTspice 0.6398 V and WDF 0.6451 V.
- The largest difference is 9.5 mV (1.10 ms). It appears at the corner where the diode conducts again and the voltage starts to rise.
- Run at 192 kHz (4 times), the difference falls below 1 mV ([tests/test_ltspice.py](../tests/test_ltspice.py)). The difference comes from the coarseness of the step.

Verdict: correct and practical (○). Even with a diode, the difference is 0.67% of the swing. With a step 4 times as fine it shrinks below 1 mV.

## RC ladder (3 stages)

The circuits for counting ticks in [01-test-circuits.en.md](01-test-circuits.en.md) were also compared with LTspice under the same conditions.
The LTspice netlists are [rc-ladder-3.cir](../spice/rc-ladder-3.cir) and [resistor-chain-4.cir](../spice/resistor-chain-4.cir).

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. A RC ladder (3 stages)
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
notes:
  - text 14,1.6 small blue center: out
style:
  pitch: 1.2
```

![Schematic](out/circuit/02-wdf-vs-spice-results.en-4.svg)

The input is a 1 V step. The quantity watched is the voltage of out (across the last capacitor C2). WDF uses 32 ticks per sample.

```graph
# Graph (tommie-fence graph fence)
title: Fig. 07 3-stage RC ladder, transient response (out voltage)
lang: en
x: Time ms 0..2
y: Voltage V 0..1.2
lines:
  Vs (input) V:
    - 0 0
    - 0.02083 1
    - 2 1
  LTspice V:
    - 0.00000 0.00000
    - 0.01042 0.00002
    - 0.02083 0.00029
    - 0.03125 0.00133
    - 0.04167 0.00359
    - 0.05208 0.00731
    - 0.06250 0.01254
    - 0.07292 0.01924
    - 0.08333 0.02732
    - 0.09375 0.03664
    - 0.10417 0.04704
    - 0.11458 0.05838
    - 0.12500 0.07051
    - 0.13542 0.08330
    - 0.14583 0.09662
    - 0.15625 0.11036
    - 0.16667 0.12442
    - 0.17708 0.13871
    - 0.18750 0.15317
    - 0.19792 0.16772
    - 0.20833 0.18231
    - 0.21875 0.19690
    - 0.22917 0.21144
    - 0.23958 0.22589
    - 0.25000 0.24024
    - 0.26042 0.25446
    - 0.27083 0.26852
    - 0.28125 0.28241
    - 0.29167 0.29613
    - 0.30208 0.30965
    - 0.31250 0.32297
    - 0.32292 0.33609
    - 0.33333 0.34900
    - 0.34375 0.36169
    - 0.35417 0.37417
    - 0.36458 0.38643
    - 0.37500 0.39848
    - 0.38542 0.41030
    - 0.39583 0.42192
    - 0.40625 0.43331
    - 0.41667 0.44450
    - 0.42708 0.45548
    - 0.43750 0.46624
    - 0.44792 0.47680
    - 0.45833 0.48716
    - 0.46875 0.49732
    - 0.47917 0.50729
    - 0.48958 0.51706
    - 0.50000 0.52664
    - 0.51042 0.53603
    - 0.52083 0.54524
    - 0.53125 0.55427
    - 0.54167 0.56312
    - 0.55208 0.57180
    - 0.56250 0.58030
    - 0.57292 0.58864
    - 0.58333 0.59681
    - 0.59375 0.60482
    - 0.60417 0.61268
    - 0.61458 0.62037
    - 0.62500 0.62792
    - 0.63542 0.63532
    - 0.64583 0.64256
    - 0.65625 0.64967
    - 0.66667 0.65663
    - 0.67708 0.66346
    - 0.68750 0.67015
    - 0.69792 0.67671
    - 0.70833 0.68314
    - 0.71875 0.68943
    - 0.72917 0.69561
    - 0.73958 0.70166
    - 0.75000 0.70759
    - 0.76042 0.71341
    - 0.77083 0.71911
    - 0.78125 0.72469
    - 0.79167 0.73016
    - 0.80208 0.73553
    - 0.81250 0.74079
    - 0.82292 0.74594
    - 0.83333 0.75099
    - 0.84375 0.75595
    - 0.85417 0.76080
    - 0.86458 0.76555
    - 0.87500 0.77022
    - 0.88542 0.77478
    - 0.89583 0.77926
    - 0.90625 0.78365
    - 0.91667 0.78795
    - 0.92708 0.79217
    - 0.93750 0.79630
    - 0.94792 0.80035
    - 0.95833 0.80432
    - 0.96875 0.80821
    - 0.97917 0.81203
    - 0.98958 0.81576
    - 1.00000 0.81943
    - 1.01042 0.82302
    - 1.02083 0.82654
    - 1.03125 0.82999
    - 1.04167 0.83337
    - 1.05208 0.83668
    - 1.06250 0.83993
    - 1.07292 0.84311
    - 1.08333 0.84623
    - 1.09375 0.84929
    - 1.10417 0.85229
    - 1.11458 0.85522
    - 1.12500 0.85810
    - 1.13542 0.86092
    - 1.14583 0.86369
    - 1.15625 0.86640
    - 1.16667 0.86906
    - 1.17708 0.87166
    - 1.18750 0.87421
    - 1.19792 0.87671
    - 1.20833 0.87916
    - 1.21875 0.88157
    - 1.22917 0.88392
    - 1.23958 0.88623
    - 1.25000 0.88849
    - 1.26042 0.89071
    - 1.27083 0.89288
    - 1.28125 0.89501
    - 1.29167 0.89710
    - 1.30208 0.89915
    - 1.31250 0.90115
    - 1.32292 0.90312
    - 1.33333 0.90504
    - 1.34375 0.90693
    - 1.35417 0.90878
    - 1.36458 0.91060
    - 1.37500 0.91237
    - 1.38542 0.91412
    - 1.39583 0.91582
    - 1.40625 0.91750
    - 1.41667 0.91914
    - 1.42708 0.92075
    - 1.43750 0.92232
    - 1.44792 0.92387
    - 1.45833 0.92538
    - 1.46875 0.92686
    - 1.47917 0.92832
    - 1.48958 0.92974
    - 1.50000 0.93114
    - 1.51042 0.93251
    - 1.52083 0.93385
    - 1.53125 0.93517
    - 1.54167 0.93646
    - 1.55208 0.93772
    - 1.56250 0.93896
    - 1.57292 0.94017
    - 1.58333 0.94136
    - 1.59375 0.94253
    - 1.60417 0.94367
    - 1.61458 0.94479
    - 1.62500 0.94589
    - 1.63542 0.94696
    - 1.64583 0.94802
    - 1.65625 0.94905
    - 1.66667 0.95007
    - 1.67708 0.95106
    - 1.68750 0.95203
    - 1.69792 0.95299
    - 1.70833 0.95392
    - 1.71875 0.95484
    - 1.72917 0.95573
    - 1.73958 0.95661
    - 1.75000 0.95748
    - 1.76042 0.95832
    - 1.77083 0.95915
    - 1.78125 0.95996
    - 1.79167 0.96076
    - 1.80208 0.96154
    - 1.81250 0.96230
    - 1.82292 0.96305
    - 1.83333 0.96379
    - 1.84375 0.96451
    - 1.85417 0.96521
    - 1.86458 0.96591
    - 1.87500 0.96658
    - 1.88542 0.96725
    - 1.89583 0.96790
    - 1.90625 0.96854
    - 1.91667 0.96916
    - 1.92708 0.96978
    - 1.93750 0.97038
    - 1.94792 0.97097
    - 1.95833 0.97154
    - 1.96875 0.97211
    - 1.97917 0.97266
    - 1.98958 0.97321
    - 2.00000 0.97374
data: 02-wdf-rc-ladder-3.csv computed
colors:
  LTspice V: blue
  WDF V: red
notes:
  - mark 0.5
  - mark 1
  - text below: ○ is the WDF value at every sample (48 kHz)
```

![Graph](out/graph/02-wdf-vs-spice-results.en-4.svg)

| Time | LTspice | WDF |
| --- | --- | --- |
| 0.25 ms | 0.2402 V | 0.2400 V |
| 0.5 ms | 0.5266 V | 0.5266 V |
| 1 ms | 0.8194 V | 0.8195 V |
| 2 ms | 0.9737 V | 0.9738 V |

- The largest difference is 0.6 mV, in the second sample (0.042 ms) right after the rise.
- The difference from the reference computation solved with the same trapezoidal rule is 3e-15 V. It has fully settled in 32 ticks.

Verdict: correct and practical (○). The difference is 0.6 mV (0.06% of the swing).

## Resistor chain (4 resistors)

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. B Resistor chain (4 resistors)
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
notes:
  - text 14.5,1.6 small blue center: out
style:
  pitch: 1.2
```

![Schematic](out/circuit/02-wdf-vs-spice-results.en-5.svg)

The input is a 1 V step. The quantity watched is the voltage of out (across the load RL).
There is no C and no L, so the correct output is the input scaled by 1000/5050 (0.1980 times) with the same shape.
The waves in this circuit settle slowly, so WDF was computed two ways: 8 ticks and 32 ticks per sample.

```graph
# Graph (tommie-fence graph fence)
title: Fig. 08 4-resistor chain, transient response (out voltage)
lang: en
x: Time ms 0..0.25
y: Voltage V 0..1.2
lines:
  Vs (input) V:
    - 0 0
    - 0.02083 1
    - 0.25 1
  LTspice V:
    - 0.00000 0.00000
    - 0.02083 0.19802
    - 0.04167 0.19802
    - 0.06250 0.19802
    - 0.08333 0.19802
    - 0.10417 0.19802
    - 0.12500 0.19802
    - 0.14583 0.19802
    - 0.16667 0.19802
    - 0.18750 0.19802
    - 0.20833 0.19802
    - 0.22917 0.19802
    - 0.25000 0.19802
    - 0.27083 0.19802
    - 0.29167 0.19802
    - 0.31250 0.19802
    - 0.33333 0.19802
    - 0.35417 0.19802
    - 0.37500 0.19802
    - 0.39583 0.19802
    - 0.41667 0.19802
    - 0.43750 0.19802
    - 0.45833 0.19802
    - 0.47917 0.19802
    - 0.50000 0.19802
data: 02-wdf-resistor-chain-4.csv computed
colors:
  LTspice V: blue
  WDF 32 tick V: red
  WDF 8 tick V: green
notes:
  - mark 0.02083
  - mark 0.0625
  - text below: ○ is the WDF value at every sample (48 kHz). Red is 32 ticks, green is 8 ticks
```

![Graph](out/graph/02-wdf-vs-spice-results.en-5.svg)

| Time | LTspice | WDF 8 ticks | WDF 32 ticks |
| --- | --- | --- | --- |
| 0.021 ms (sample 1) | 0.1980 V | 0.1056 V | 0.1974 V |
| 0.042 ms (sample 2) | 0.1980 V | 0.1803 V | 0.1980 V |
| 0.063 ms (sample 3) | 0.1980 V | 0.1946 V | 0.1980 V |
| 0.125 ms (sample 6) | 0.1980 V | 0.1980 V | 0.1980 V |

- At 32 ticks, the largest difference is 0.6 mV (sample 1). From sample 2 on they agree.
- At 8 ticks, sample 1 has a difference of 92 mV. The waves do not fully settle within one sample, and the output rises late.
  The waves carry over to the next sample, so it catches up to the correct value over a few samples.
- At 128 ticks, the difference from the reference computation drops to 2e-12 V.
- In a circuit that is a long series chain with no part to ground, too few ticks show up as "lag".
  The value it settles to is correct whatever the number of ticks.

Verdict: correct, and practical at 32 ticks (○). The value it settles to is correct whatever the number of ticks. Too few ticks show up as lag, so it cannot go below 32 ticks.

## LC low-pass filter (5th order)

The 5 circuits below were added to try shapes that the 5 above do not have.
The LTspice netlists are [lc-lowpass-5.cir](../spice/lc-lowpass-5.cir), [twin-t.cir](../spice/twin-t.cir),
[clipper.cir](../spice/clipper.cir) and [doubler.cir](../spice/doubler.cir).

It has a Butterworth response with a cutoff frequency of 5 kHz, terminated in 50 Ω at both ends. Both pins of inductors L2 and L4 go to nets, and neither is to ground.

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

![Schematic](out/circuit/02-wdf-vs-spice-results.en-6.svg)

The input is a 1 V step. The quantity watched is the voltage of out (across RL). It settles to 0.5 V (the divider of Rs and RL).

```graph
# Graph (tommie-fence graph fence)
title: Fig. 10 5th-order LC low-pass, transient (out voltage)
lang: en
x: Time ms 0..1
y: Voltage V 0..1.2
lines:
  Vs (input) V:
    - 0 0
    - 0.02083 1
    - 1 1
  LTspice V:
    - 0.00000 0.0000
    - 0.00521 0.0000
    - 0.01042 0.0000
    - 0.01562 0.0000
    - 0.02083 0.0001
    - 0.02604 0.0002
    - 0.03125 0.0006
    - 0.03646 0.0014
    - 0.04167 0.0028
    - 0.04688 0.0051
    - 0.05208 0.0086
    - 0.05729 0.0137
    - 0.06250 0.0205
    - 0.06771 0.0293
    - 0.07292 0.0404
    - 0.07812 0.0538
    - 0.08333 0.0697
    - 0.08854 0.0880
    - 0.09375 0.1086
    - 0.09896 0.1315
    - 0.10417 0.1563
    - 0.10938 0.1828
    - 0.11458 0.2107
    - 0.11979 0.2396
    - 0.12500 0.2690
    - 0.13021 0.2987
    - 0.13542 0.3282
    - 0.14062 0.3571
    - 0.14583 0.3851
    - 0.15104 0.4116
    - 0.15625 0.4366
    - 0.16146 0.4597
    - 0.16667 0.4806
    - 0.17188 0.4992
    - 0.17708 0.5155
    - 0.18229 0.5292
    - 0.18750 0.5405
    - 0.19271 0.5494
    - 0.19792 0.5559
    - 0.20312 0.5602
    - 0.20833 0.5624
    - 0.21354 0.5627
    - 0.21875 0.5613
    - 0.22396 0.5584
    - 0.22917 0.5544
    - 0.23438 0.5493
    - 0.23958 0.5435
    - 0.24479 0.5371
    - 0.25000 0.5305
    - 0.25521 0.5237
    - 0.26042 0.5170
    - 0.26562 0.5106
    - 0.27083 0.5045
    - 0.27604 0.4990
    - 0.28125 0.4940
    - 0.28646 0.4897
    - 0.29167 0.4861
    - 0.29688 0.4832
    - 0.30208 0.4810
    - 0.30729 0.4795
    - 0.31250 0.4788
    - 0.31771 0.4786
    - 0.32292 0.4790
    - 0.32812 0.4799
    - 0.33333 0.4813
    - 0.33854 0.4830
    - 0.34375 0.4849
    - 0.34896 0.4871
    - 0.35417 0.4894
    - 0.35938 0.4917
    - 0.36458 0.4941
    - 0.36979 0.4963
    - 0.37500 0.4985
    - 0.38021 0.5004
    - 0.38542 0.5022
    - 0.39062 0.5038
    - 0.39583 0.5051
    - 0.40104 0.5061
    - 0.40625 0.5069
    - 0.41146 0.5074
    - 0.41667 0.5077
    - 0.42188 0.5078
    - 0.42708 0.5077
    - 0.43229 0.5073
    - 0.43750 0.5069
    - 0.44271 0.5063
    - 0.44792 0.5056
    - 0.45312 0.5048
    - 0.45833 0.5040
    - 0.46354 0.5031
    - 0.46875 0.5023
    - 0.47396 0.5015
    - 0.47917 0.5007
    - 0.48438 0.4999
    - 0.48958 0.4993
    - 0.49479 0.4987
    - 0.50000 0.4982
    - 0.50521 0.4978
    - 0.51042 0.4975
    - 0.51562 0.4973
    - 0.52083 0.4972
    - 0.52604 0.4972
    - 0.53125 0.4972
    - 0.53646 0.4973
    - 0.54167 0.4975
    - 0.54688 0.4977
    - 0.55208 0.4979
    - 0.55729 0.4982
    - 0.56250 0.4985
    - 0.56771 0.4988
    - 0.57292 0.4991
    - 0.57812 0.4994
    - 0.58333 0.4997
    - 0.58854 0.5000
    - 0.59375 0.5002
    - 0.59896 0.5004
    - 0.60417 0.5006
    - 0.60938 0.5008
    - 0.61458 0.5009
    - 0.61979 0.5009
    - 0.62500 0.5010
    - 0.63021 0.5010
    - 0.63542 0.5010
    - 0.64062 0.5010
    - 0.64583 0.5009
    - 0.65104 0.5009
    - 0.65625 0.5008
    - 0.66146 0.5007
    - 0.66667 0.5006
    - 0.67188 0.5005
    - 0.67708 0.5003
    - 0.68229 0.5002
    - 0.68750 0.5001
    - 0.69271 0.5000
    - 0.69792 0.4999
    - 0.70312 0.4999
    - 0.70833 0.4998
    - 0.71354 0.4997
    - 0.71875 0.4997
    - 0.72396 0.4997
    - 0.72917 0.4996
    - 0.73438 0.4996
    - 0.73958 0.4996
    - 0.74479 0.4996
    - 0.75000 0.4997
    - 0.75521 0.4997
    - 0.76042 0.4997
    - 0.76562 0.4998
    - 0.77083 0.4998
    - 0.77604 0.4998
    - 0.78125 0.4999
    - 0.78646 0.4999
    - 0.79167 0.4999
    - 0.79688 0.5000
    - 0.80208 0.5000
    - 0.80729 0.5000
    - 0.81250 0.5001
    - 0.81771 0.5001
    - 0.82292 0.5001
    - 0.82812 0.5001
    - 0.83333 0.5001
    - 0.83854 0.5001
    - 0.84375 0.5001
    - 0.84896 0.5001
    - 0.85417 0.5001
    - 0.85938 0.5001
    - 0.86458 0.5001
    - 0.86979 0.5001
    - 0.87500 0.5001
    - 0.88021 0.5001
    - 0.88542 0.5001
    - 0.89062 0.5000
    - 0.89583 0.5000
    - 0.90104 0.5000
    - 0.90625 0.5000
    - 0.91146 0.5000
    - 0.91667 0.5000
    - 0.92188 0.5000
    - 0.92708 0.5000
    - 0.93229 0.5000
    - 0.93750 0.5000
    - 0.94271 0.5000
    - 0.94792 0.5000
    - 0.95312 0.5000
    - 0.95833 0.5000
    - 0.96354 0.5000
    - 0.96875 0.5000
    - 0.97396 0.5000
    - 0.97917 0.5000
    - 0.98438 0.5000
    - 0.98958 0.5000
    - 0.99479 0.5000
    - 1.00000 0.5000
data: 02-wdf-lc-lowpass-5.csv computed
colors:
  LTspice V: blue
  WDF V: red
notes:
  - mark 0.125
  - mark 0.25
  - text below: ○ is the WDF value at every sample (48 kHz)
```

![Graph](out/graph/02-wdf-vs-spice-results.en-6.svg)

| Time | LTspice | WDF |
| --- | --- | --- |
| 0.125 ms | 0.2690 V | 0.2584 V |
| 0.25 ms | 0.5305 V | 0.5426 V |
| 0.5 ms | 0.4982 V | 0.4992 V |
| 1 ms | 0.5000 V | 0.4999 V |

- The largest difference is 12.9 mV (0.146 ms), in the first rise. From 1 ms on the difference is less than 0.05 mV.
- The overshoot peak is 0.5628 V (0.212 ms) in LTspice, and 0.5686 V (0.208 ms) in the WDF samples.
  A 5 kHz oscillation is followed at 48 kHz, so one period has only about 10 samples and the shape of the peak is coarse.
- The difference from the reference computation solved with the same trapezoidal rule is 8e-16 V. The waves settle quickly within one sample, reaching 24-bit precision in 7 ticks.

Verdict: correct, but conditional at 48 kHz (△). The 12.9 mV difference is 2.3% of the swing, and comes from the coarseness of following the oscillation at the 5 kHz cutoff frequency with about 10 samples.
At 96 kHz the difference becomes 3.3 mV (0.6%). From 1 ms on the difference is less than 0.05 mV.

## Twin-T notch filter

A resistor path (R1, R2, C3) and a capacitor path (C1, C2, R3) lie side by side between the input n1 and the output out.
The notch frequency is 1/(2πRC) = 1.59 kHz (R = 10 kΩ, C = 10 nF). The 2 paths meet at out.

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

![Schematic](out/circuit/02-wdf-vs-spice-results.en-7.svg)

The input is a 1 V step. The quantity watched is the voltage of out (across RL).
The fast part of the step reaches out at once through the capacitor path, and the slow part comes later through the resistor path.
WDF was computed two ways: 8 ticks and 32 ticks per sample.

```graph
# Graph (tommie-fence graph fence)
title: Fig. 12 Twin-T notch, transient response (out voltage)
lang: en
x: Time ms 0..2
y: Voltage V 0..1.2
lines:
  Vs (input) V:
    - 0 0
    - 0.02083 1
    - 2 1
  LTspice V:
    - 0.00000 0.0000
    - 0.01042 0.3980
    - 0.02083 0.6571
    - 0.03125 0.4294
    - 0.04167 0.2855
    - 0.05208 0.1977
    - 0.06250 0.1473
    - 0.07292 0.1215
    - 0.08333 0.1122
    - 0.09375 0.1136
    - 0.10417 0.1220
    - 0.11458 0.1348
    - 0.12500 0.1503
    - 0.13542 0.1675
    - 0.14583 0.1856
    - 0.15625 0.2040
    - 0.16667 0.2225
    - 0.17708 0.2409
    - 0.18750 0.2589
    - 0.19792 0.2766
    - 0.20833 0.2939
    - 0.21875 0.3107
    - 0.22917 0.3270
    - 0.23958 0.3428
    - 0.25000 0.3582
    - 0.26042 0.3731
    - 0.27083 0.3876
    - 0.28125 0.4016
    - 0.29167 0.4152
    - 0.30208 0.4283
    - 0.31250 0.4411
    - 0.32292 0.4534
    - 0.33333 0.4654
    - 0.34375 0.4769
    - 0.35417 0.4881
    - 0.36458 0.4990
    - 0.37500 0.5095
    - 0.38542 0.5197
    - 0.39583 0.5296
    - 0.40625 0.5391
    - 0.41667 0.5484
    - 0.42708 0.5573
    - 0.43750 0.5660
    - 0.44792 0.5744
    - 0.45833 0.5826
    - 0.46875 0.5904
    - 0.47917 0.5981
    - 0.48958 0.6055
    - 0.50000 0.6126
    - 0.51042 0.6196
    - 0.52083 0.6263
    - 0.53125 0.6328
    - 0.54167 0.6391
    - 0.55208 0.6452
    - 0.56250 0.6511
    - 0.57292 0.6569
    - 0.58333 0.6624
    - 0.59375 0.6678
    - 0.60417 0.6730
    - 0.61458 0.6780
    - 0.62500 0.6829
    - 0.63542 0.6876
    - 0.64583 0.6922
    - 0.65625 0.6966
    - 0.66667 0.7009
    - 0.67708 0.7051
    - 0.68750 0.7091
    - 0.69792 0.7130
    - 0.70833 0.7168
    - 0.71875 0.7204
    - 0.72917 0.7240
    - 0.73958 0.7274
    - 0.75000 0.7307
    - 0.76042 0.7340
    - 0.77083 0.7371
    - 0.78125 0.7401
    - 0.79167 0.7430
    - 0.80208 0.7459
    - 0.81250 0.7486
    - 0.82292 0.7513
    - 0.83333 0.7538
    - 0.84375 0.7563
    - 0.85417 0.7587
    - 0.86458 0.7611
    - 0.87500 0.7633
    - 0.88542 0.7655
    - 0.89583 0.7677
    - 0.90625 0.7697
    - 0.91667 0.7717
    - 0.92708 0.7736
    - 0.93750 0.7755
    - 0.94792 0.7773
    - 0.95833 0.7791
    - 0.96875 0.7808
    - 0.97917 0.7824
    - 0.98958 0.7840
    - 1.00000 0.7855
    - 1.01042 0.7870
    - 1.02083 0.7885
    - 1.03125 0.7899
    - 1.04167 0.7912
    - 1.05208 0.7926
    - 1.06250 0.7938
    - 1.07292 0.7951
    - 1.08333 0.7963
    - 1.09375 0.7974
    - 1.10417 0.7985
    - 1.11458 0.7996
    - 1.12500 0.8007
    - 1.13542 0.8017
    - 1.14583 0.8027
    - 1.15625 0.8036
    - 1.16667 0.8046
    - 1.17708 0.8054
    - 1.18750 0.8063
    - 1.19792 0.8072
    - 1.20833 0.8080
    - 1.21875 0.8088
    - 1.22917 0.8095
    - 1.23958 0.8103
    - 1.25000 0.8110
    - 1.26042 0.8117
    - 1.27083 0.8123
    - 1.28125 0.8130
    - 1.29167 0.8136
    - 1.30208 0.8142
    - 1.31250 0.8148
    - 1.32292 0.8154
    - 1.33333 0.8159
    - 1.34375 0.8165
    - 1.35417 0.8170
    - 1.36458 0.8175
    - 1.37500 0.8180
    - 1.38542 0.8185
    - 1.39583 0.8189
    - 1.40625 0.8194
    - 1.41667 0.8198
    - 1.42708 0.8202
    - 1.43750 0.8206
    - 1.44792 0.8210
    - 1.45833 0.8214
    - 1.46875 0.8217
    - 1.47917 0.8221
    - 1.48958 0.8224
    - 1.50000 0.8228
    - 1.51042 0.8231
    - 1.52083 0.8234
    - 1.53125 0.8237
    - 1.54167 0.8240
    - 1.55208 0.8243
    - 1.56250 0.8246
    - 1.57292 0.8248
    - 1.58333 0.8251
    - 1.59375 0.8253
    - 1.60417 0.8256
    - 1.61458 0.8258
    - 1.62500 0.8260
    - 1.63542 0.8262
    - 1.64583 0.8265
    - 1.65625 0.8267
    - 1.66667 0.8269
    - 1.67708 0.8271
    - 1.68750 0.8272
    - 1.69792 0.8274
    - 1.70833 0.8276
    - 1.71875 0.8278
    - 1.72917 0.8279
    - 1.73958 0.8281
    - 1.75000 0.8282
    - 1.76042 0.8284
    - 1.77083 0.8285
    - 1.78125 0.8287
    - 1.79167 0.8288
    - 1.80208 0.8289
    - 1.81250 0.8291
    - 1.82292 0.8292
    - 1.83333 0.8293
    - 1.84375 0.8294
    - 1.85417 0.8295
    - 1.86458 0.8297
    - 1.87500 0.8298
    - 1.88542 0.8299
    - 1.89583 0.8300
    - 1.90625 0.8301
    - 1.91667 0.8301
    - 1.92708 0.8302
    - 1.93750 0.8303
    - 1.94792 0.8304
    - 1.95833 0.8305
    - 1.96875 0.8306
    - 1.97917 0.8306
    - 1.98958 0.8307
    - 2.00000 0.8308
data: 02-wdf-twin-t.csv computed
colors:
  LTspice V: blue
  WDF 32 tick V: red
  WDF 8 tick V: green
notes:
  - mark 0.0625
  - mark 0.25
  - text below: ○ is the WDF value at every sample (48 kHz). Red is 32 ticks, green is 8 ticks
```

![Graph](out/graph/02-wdf-vs-spice-results.en-7.svg)

| Time | LTspice | WDF 8 ticks | WDF 32 ticks |
| --- | --- | --- | --- |
| 0.021 ms (sample 1) | 0.6571 V | 0.6310 V | 0.6861 V |
| 0.063 ms (sample 3) | 0.1473 V | 0.1167 V | 0.1382 V |
| 0.25 ms | 0.3582 V | 0.3428 V | 0.3581 V |
| 1 ms | 0.7855 V | 0.7816 V | 0.7856 V |

- At 32 ticks, the largest difference is 29.1 mV, in the first sample right after the step. From 1 ms on the difference is less than 0.05 mV.
  out jumps to 0.66 V in sample 1 and falls to 0.15 V by sample 3. The coarseness of following this fast motion with the 48 kHz step becomes the difference.
- At 8 ticks the difference becomes 112 mV, and 4 mV still remains at 1 ms.
- It takes 42 ticks to settle to 24-bit precision. That is more than the 10 ticks of the bridge circuit and the 20 ticks of the ringing bridge circuit.
  Stopping at 32 ticks leaves a difference of 5e-6 V from the reference computation. That is small next to the difference from LTspice (the coarseness of the step).

Verdict: correct, but conditional (△). The 29.1 mV (3.5%) difference is only in sample 1 right after the step; from sample 5 on it drops to 4.7 mV (0.56%).
24-bit precision needs 42 ticks, but 32 ticks is enough for the difference from LTspice.

## Diode clipper

Two diodes in opposite directions clip the voltage of out at about 0.65 V, both positive and negative.
Two nonlinear parts connect to one net.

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

![Schematic](out/circuit/02-wdf-vs-spice-results.en-8.svg)

The input is the same 1 kHz sine wave of amplitude 2 V as for the detector circuit. The quantity watched is the voltage of out.
C1 with R1 gives a time constant of 47 µs. Making this shorter than one sample (20.8 µs) makes the difference larger through the coarseness of the step (17.6 mV at 10 nF).

```graph
# Graph (tommie-fence graph fence)
title: Fig. 14 Diode clipper, transient response (out voltage)
lang: en
x: Time ms 0..3
y: Voltage V -2..2
lines:
  Vs (input) V: 2*sin(2*pi*x)
  LTspice V:
    - 0.00000 0.0000
    - 0.01042 0.0129
    - 0.02083 0.0481
    - 0.03125 0.1013
    - 0.04167 0.1687
    - 0.05208 0.2473
    - 0.06250 0.3344
    - 0.07292 0.4271
    - 0.08333 0.5190
    - 0.09375 0.5867
    - 0.10417 0.6124
    - 0.11458 0.6216
    - 0.12500 0.6280
    - 0.13542 0.6331
    - 0.14583 0.6375
    - 0.15625 0.6411
    - 0.16667 0.6442
    - 0.17708 0.6467
    - 0.18750 0.6490
    - 0.19792 0.6506
    - 0.20833 0.6522
    - 0.21875 0.6532
    - 0.22917 0.6540
    - 0.23958 0.6544
    - 0.25000 0.6547
    - 0.26042 0.6545
    - 0.27083 0.6542
    - 0.28125 0.6534
    - 0.29167 0.6526
    - 0.30208 0.6512
    - 0.31250 0.6496
    - 0.32292 0.6476
    - 0.33333 0.6453
    - 0.34375 0.6424
    - 0.35417 0.6392
    - 0.36458 0.6353
    - 0.37500 0.6308
    - 0.38542 0.6255
    - 0.39583 0.6194
    - 0.40625 0.6119
    - 0.41667 0.6030
    - 0.42708 0.5920
    - 0.43750 0.5782
    - 0.44792 0.5604
    - 0.45833 0.5370
    - 0.46875 0.5058
    - 0.47917 0.4640
    - 0.48958 0.4100
    - 0.50000 0.3433
    - 0.51042 0.2650
    - 0.52083 0.1768
    - 0.53125 0.0809
    - 0.54167 -0.0213
    - 0.55208 -0.1279
    - 0.56250 -0.2378
    - 0.57292 -0.3496
    - 0.58333 -0.4610
    - 0.59375 -0.5593
    - 0.60417 -0.6085
    - 0.61458 -0.6214
    - 0.62500 -0.6280
    - 0.63542 -0.6331
    - 0.64583 -0.6375
    - 0.65625 -0.6411
    - 0.66667 -0.6442
    - 0.67708 -0.6467
    - 0.68750 -0.6490
    - 0.69792 -0.6506
    - 0.70833 -0.6522
    - 0.71875 -0.6532
    - 0.72917 -0.6540
    - 0.73958 -0.6544
    - 0.75000 -0.6547
    - 0.76042 -0.6545
    - 0.77083 -0.6542
    - 0.78125 -0.6534
    - 0.79167 -0.6526
    - 0.80208 -0.6512
    - 0.81250 -0.6496
    - 0.82292 -0.6476
    - 0.83333 -0.6453
    - 0.84375 -0.6424
    - 0.85417 -0.6392
    - 0.86458 -0.6353
    - 0.87500 -0.6308
    - 0.88542 -0.6255
    - 0.89583 -0.6194
    - 0.90625 -0.6119
    - 0.91667 -0.6030
    - 0.92708 -0.5920
    - 0.93750 -0.5782
    - 0.94792 -0.5604
    - 0.95833 -0.5370
    - 0.96875 -0.5058
    - 0.97917 -0.4640
    - 0.98958 -0.4100
    - 1.00000 -0.3433
    - 1.01042 -0.2650
    - 1.02083 -0.1768
    - 1.03125 -0.0809
    - 1.04167 0.0213
    - 1.05208 0.1279
    - 1.06250 0.2378
    - 1.07292 0.3496
    - 1.08333 0.4610
    - 1.09375 0.5593
    - 1.10417 0.6085
    - 1.11458 0.6214
    - 1.12500 0.6280
    - 1.13542 0.6331
    - 1.14583 0.6375
    - 1.15625 0.6411
    - 1.16667 0.6442
    - 1.17708 0.6467
    - 1.18750 0.6490
    - 1.19792 0.6506
    - 1.20833 0.6522
    - 1.21875 0.6532
    - 1.22917 0.6540
    - 1.23958 0.6544
    - 1.25000 0.6547
    - 1.26042 0.6545
    - 1.27083 0.6542
    - 1.28125 0.6534
    - 1.29167 0.6526
    - 1.30208 0.6512
    - 1.31250 0.6496
    - 1.32292 0.6476
    - 1.33333 0.6453
    - 1.34375 0.6424
    - 1.35417 0.6392
    - 1.36458 0.6353
    - 1.37500 0.6308
    - 1.38542 0.6255
    - 1.39583 0.6194
    - 1.40625 0.6119
    - 1.41667 0.6030
    - 1.42708 0.5920
    - 1.43750 0.5782
    - 1.44792 0.5604
    - 1.45833 0.5370
    - 1.46875 0.5058
    - 1.47917 0.4640
    - 1.48958 0.4100
    - 1.50000 0.3433
    - 1.51042 0.2650
    - 1.52083 0.1768
    - 1.53125 0.0809
    - 1.54167 -0.0213
    - 1.55208 -0.1279
    - 1.56250 -0.2378
    - 1.57292 -0.3496
    - 1.58333 -0.4610
    - 1.59375 -0.5593
    - 1.60417 -0.6085
    - 1.61458 -0.6214
    - 1.62500 -0.6280
    - 1.63542 -0.6331
    - 1.64583 -0.6375
    - 1.65625 -0.6411
    - 1.66667 -0.6442
    - 1.67708 -0.6467
    - 1.68750 -0.6490
    - 1.69792 -0.6506
    - 1.70833 -0.6522
    - 1.71875 -0.6532
    - 1.72917 -0.6540
    - 1.73958 -0.6544
    - 1.75000 -0.6547
    - 1.76042 -0.6545
    - 1.77083 -0.6542
    - 1.78125 -0.6534
    - 1.79167 -0.6526
    - 1.80208 -0.6512
    - 1.81250 -0.6496
    - 1.82292 -0.6476
    - 1.83333 -0.6453
    - 1.84375 -0.6424
    - 1.85417 -0.6392
    - 1.86458 -0.6353
    - 1.87500 -0.6308
    - 1.88542 -0.6255
    - 1.89583 -0.6194
    - 1.90625 -0.6119
    - 1.91667 -0.6030
    - 1.92708 -0.5920
    - 1.93750 -0.5782
    - 1.94792 -0.5604
    - 1.95833 -0.5370
    - 1.96875 -0.5058
    - 1.97917 -0.4640
    - 1.98958 -0.4100
    - 2.00000 -0.3433
    - 2.01042 -0.2650
    - 2.02083 -0.1768
    - 2.03125 -0.0809
    - 2.04167 0.0213
    - 2.05208 0.1279
    - 2.06250 0.2378
    - 2.07292 0.3496
    - 2.08333 0.4610
    - 2.09375 0.5593
    - 2.10417 0.6085
    - 2.11458 0.6214
    - 2.12500 0.6280
    - 2.13542 0.6331
    - 2.14583 0.6375
    - 2.15625 0.6411
    - 2.16667 0.6442
    - 2.17708 0.6467
    - 2.18750 0.6490
    - 2.19792 0.6506
    - 2.20833 0.6522
    - 2.21875 0.6532
    - 2.22917 0.6540
    - 2.23958 0.6544
    - 2.25000 0.6547
    - 2.26042 0.6545
    - 2.27083 0.6542
    - 2.28125 0.6534
    - 2.29167 0.6526
    - 2.30208 0.6512
    - 2.31250 0.6496
    - 2.32292 0.6476
    - 2.33333 0.6453
    - 2.34375 0.6424
    - 2.35417 0.6392
    - 2.36458 0.6353
    - 2.37500 0.6308
    - 2.38542 0.6255
    - 2.39583 0.6194
    - 2.40625 0.6119
    - 2.41667 0.6030
    - 2.42708 0.5920
    - 2.43750 0.5782
    - 2.44792 0.5604
    - 2.45833 0.5370
    - 2.46875 0.5058
    - 2.47917 0.4640
    - 2.48958 0.4100
    - 2.50000 0.3433
    - 2.51042 0.2650
    - 2.52083 0.1768
    - 2.53125 0.0809
    - 2.54167 -0.0213
    - 2.55208 -0.1279
    - 2.56250 -0.2378
    - 2.57292 -0.3496
    - 2.58333 -0.4610
    - 2.59375 -0.5593
    - 2.60417 -0.6085
    - 2.61458 -0.6214
    - 2.62500 -0.6280
    - 2.63542 -0.6331
    - 2.64583 -0.6375
    - 2.65625 -0.6411
    - 2.66667 -0.6442
    - 2.67708 -0.6467
    - 2.68750 -0.6490
    - 2.69792 -0.6506
    - 2.70833 -0.6522
    - 2.71875 -0.6532
    - 2.72917 -0.6540
    - 2.73958 -0.6544
    - 2.75000 -0.6547
    - 2.76042 -0.6545
    - 2.77083 -0.6542
    - 2.78125 -0.6534
    - 2.79167 -0.6526
    - 2.80208 -0.6512
    - 2.81250 -0.6496
    - 2.82292 -0.6476
    - 2.83333 -0.6453
    - 2.84375 -0.6424
    - 2.85417 -0.6392
    - 2.86458 -0.6353
    - 2.87500 -0.6308
    - 2.88542 -0.6255
    - 2.89583 -0.6194
    - 2.90625 -0.6119
    - 2.91667 -0.6030
    - 2.92708 -0.5920
    - 2.93750 -0.5782
    - 2.94792 -0.5604
    - 2.95833 -0.5370
    - 2.96875 -0.5058
    - 2.97917 -0.4640
    - 2.98958 -0.4100
    - 3.00000 -0.3433
data: 02-wdf-clipper.csv computed
colors:
  LTspice V: blue
  WDF V: red
notes:
  - mark 0.25
  - mark 0.75
  - text below: ○ is the WDF value at every sample (48 kHz)
```

![Graph](out/graph/02-wdf-vs-spice-results.en-8.svg)

| Time | LTspice | WDF |
| --- | --- | --- |
| 0.25 ms | 0.6547 V | 0.6548 V |
| 0.5 ms | 0.3433 V | 0.3429 V |
| 0.75 ms | −0.6547 V | −0.6549 V |
| 3 ms | −0.3433 V | −0.3429 V |

- The height of the clipped peaks is ±0.6547 V in LTspice and ±0.6549 V in WDF.
- The largest difference is 6.8 mV (0.083 ms). It appears at the corner where a diode starts to conduct.
- The difference from the reference computation solved with the same trapezoidal rule is 6e-6 V (32 ticks). Even with 2 diodes on the same net, it settles in 32 ticks.

Verdict: correct and practical (○). The difference is 0.52% of the swing, at the corner where a diode starts to conduct. It shrinks to 0.82 mV in the reference computation with a step 4 times as fine.

## Voltage doubler rectifier

One stage of a Cockcroft-Walton circuit (Greinacher type). C1 stores the amplitude of the input, and D2 moves the input stacked on top of it to C2.
The output heads to about twice the input amplitude minus two diode drops.
Both pins of D2 go to nets, and neither is to ground. C1 is also in series between the input and a.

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

![Schematic](out/circuit/02-wdf-vs-spice-results.en-9.svg)

The input is a 1 kHz sine wave of amplitude 2 V. The quantity watched is the voltage of out (across C2).
32 ticks was not enough for this circuit, so WDF was computed two ways: 32 ticks and 64 ticks.

```graph
# Graph (tommie-fence graph fence)
title: Fig. 16 Voltage doubler, transient response (out voltage)
lang: en
x: Time ms 0..5
y: Voltage V -2..3
lines:
  Vs (input) V: 2*sin(2*pi*x)
  LTspice V:
    - 0.00000 0.0000
    - 0.01042 0.0000
    - 0.02083 0.0000
    - 0.03125 0.0000
    - 0.04167 0.0005
    - 0.05208 0.0054
    - 0.06250 0.0258
    - 0.07292 0.0653
    - 0.08333 0.1195
    - 0.09375 0.1822
    - 0.10417 0.2492
    - 0.11458 0.3175
    - 0.12500 0.3852
    - 0.13542 0.4507
    - 0.14583 0.5136
    - 0.15625 0.5728
    - 0.16667 0.6283
    - 0.17708 0.6794
    - 0.18750 0.7261
    - 0.19792 0.7681
    - 0.20833 0.8053
    - 0.21875 0.8376
    - 0.22917 0.8650
    - 0.23958 0.8876
    - 0.25000 0.9054
    - 0.26042 0.9188
    - 0.27083 0.9281
    - 0.28125 0.9340
    - 0.29167 0.9372
    - 0.30208 0.9385
    - 0.31250 0.9388
    - 0.32292 0.9387
    - 0.33333 0.9383
    - 0.34375 0.9379
    - 0.35417 0.9374
    - 0.36458 0.9370
    - 0.37500 0.9366
    - 0.38542 0.9361
    - 0.39583 0.9357
    - 0.40625 0.9352
    - 0.41667 0.9348
    - 0.42708 0.9344
    - 0.43750 0.9339
    - 0.44792 0.9335
    - 0.45833 0.9330
    - 0.46875 0.9326
    - 0.47917 0.9322
    - 0.48958 0.9317
    - 0.50000 0.9313
    - 0.51042 0.9308
    - 0.52083 0.9304
    - 0.53125 0.9300
    - 0.54167 0.9295
    - 0.55208 0.9291
    - 0.56250 0.9286
    - 0.57292 0.9282
    - 0.58333 0.9278
    - 0.59375 0.9273
    - 0.60417 0.9269
    - 0.61458 0.9265
    - 0.62500 0.9260
    - 0.63542 0.9256
    - 0.64583 0.9251
    - 0.65625 0.9247
    - 0.66667 0.9243
    - 0.67708 0.9238
    - 0.68750 0.9234
    - 0.69792 0.9230
    - 0.70833 0.9225
    - 0.71875 0.9221
    - 0.72917 0.9217
    - 0.73958 0.9212
    - 0.75000 0.9208
    - 0.76042 0.9204
    - 0.77083 0.9199
    - 0.78125 0.9195
    - 0.79167 0.9191
    - 0.80208 0.9186
    - 0.81250 0.9182
    - 0.82292 0.9178
    - 0.83333 0.9173
    - 0.84375 0.9169
    - 0.85417 0.9165
    - 0.86458 0.9160
    - 0.87500 0.9156
    - 0.88542 0.9152
    - 0.89583 0.9147
    - 0.90625 0.9143
    - 0.91667 0.9139
    - 0.92708 0.9134
    - 0.93750 0.9130
    - 0.94792 0.9126
    - 0.95833 0.9122
    - 0.96875 0.9117
    - 0.97917 0.9113
    - 0.98958 0.9109
    - 1.00000 0.9104
    - 1.01042 0.9101
    - 1.02083 0.9113
    - 1.03125 0.9224
    - 1.04167 0.9539
    - 1.05208 1.0042
    - 1.06250 1.0674
    - 1.07292 1.1378
    - 1.08333 1.2119
    - 1.09375 1.2869
    - 1.10417 1.3613
    - 1.11458 1.4340
    - 1.12500 1.5042
    - 1.13542 1.5713
    - 1.14583 1.6349
    - 1.15625 1.6946
    - 1.16667 1.7503
    - 1.17708 1.8014
    - 1.18750 1.8481
    - 1.19792 1.8899
    - 1.20833 1.9271
    - 1.21875 1.9592
    - 1.22917 1.9864
    - 1.23958 2.0087
    - 1.25000 2.0264
    - 1.26042 2.0395
    - 1.27083 2.0485
    - 1.28125 2.0541
    - 1.29167 2.0569
    - 1.30208 2.0578
    - 1.31250 2.0576
    - 1.32292 2.0569
    - 1.33333 2.0561
    - 1.34375 2.0551
    - 1.35417 2.0541
    - 1.36458 2.0532
    - 1.37500 2.0522
    - 1.38542 2.0512
    - 1.39583 2.0503
    - 1.40625 2.0493
    - 1.41667 2.0483
    - 1.42708 2.0474
    - 1.43750 2.0464
    - 1.44792 2.0454
    - 1.45833 2.0445
    - 1.46875 2.0435
    - 1.47917 2.0425
    - 1.48958 2.0416
    - 1.50000 2.0406
    - 1.51042 2.0397
    - 1.52083 2.0387
    - 1.53125 2.0377
    - 1.54167 2.0368
    - 1.55208 2.0358
    - 1.56250 2.0349
    - 1.57292 2.0339
    - 1.58333 2.0329
    - 1.59375 2.0320
    - 1.60417 2.0310
    - 1.61458 2.0301
    - 1.62500 2.0291
    - 1.63542 2.0282
    - 1.64583 2.0272
    - 1.65625 2.0262
    - 1.66667 2.0253
    - 1.67708 2.0243
    - 1.68750 2.0234
    - 1.69792 2.0224
    - 1.70833 2.0215
    - 1.71875 2.0205
    - 1.72917 2.0196
    - 1.73958 2.0186
    - 1.75000 2.0177
    - 1.76042 2.0167
    - 1.77083 2.0158
    - 1.78125 2.0148
    - 1.79167 2.0139
    - 1.80208 2.0129
    - 1.81250 2.0120
    - 1.82292 2.0110
    - 1.83333 2.0101
    - 1.84375 2.0091
    - 1.85417 2.0082
    - 1.86458 2.0072
    - 1.87500 2.0063
    - 1.88542 2.0053
    - 1.89583 2.0044
    - 1.90625 2.0034
    - 1.91667 2.0025
    - 1.92708 2.0015
    - 1.93750 2.0006
    - 1.94792 1.9997
    - 1.95833 1.9987
    - 1.96875 1.9978
    - 1.97917 1.9968
    - 1.98958 1.9959
    - 2.00000 1.9950
    - 2.01042 1.9940
    - 2.02083 1.9931
    - 2.03125 1.9921
    - 2.04167 1.9912
    - 2.05208 1.9903
    - 2.06250 1.9893
    - 2.07292 1.9884
    - 2.08333 1.9874
    - 2.09375 1.9865
    - 2.10417 1.9859
    - 2.11458 1.9871
    - 2.12500 1.9958
    - 2.13542 2.0172
    - 2.14583 2.0501
    - 2.15625 2.0900
    - 2.16667 2.1332
    - 2.17708 2.1765
    - 2.18750 2.2183
    - 2.19792 2.2570
    - 2.20833 2.2922
    - 2.21875 2.3230
    - 2.22917 2.3494
    - 2.23958 2.3712
    - 2.25000 2.3884
    - 2.26042 2.4013
    - 2.27083 2.4101
    - 2.28125 2.4154
    - 2.29167 2.4181
    - 2.30208 2.4188
    - 2.31250 2.4185
    - 2.32292 2.4176
    - 2.33333 2.4166
    - 2.34375 2.4155
    - 2.35417 2.4143
    - 2.36458 2.4132
    - 2.37500 2.4121
    - 2.38542 2.4109
    - 2.39583 2.4098
    - 2.40625 2.4086
    - 2.41667 2.4075
    - 2.42708 2.4064
    - 2.43750 2.4052
    - 2.44792 2.4041
    - 2.45833 2.4030
    - 2.46875 2.4018
    - 2.47917 2.4007
    - 2.48958 2.3996
    - 2.50000 2.3984
    - 2.51042 2.3973
    - 2.52083 2.3962
    - 2.53125 2.3950
    - 2.54167 2.3939
    - 2.55208 2.3928
    - 2.56250 2.3917
    - 2.57292 2.3905
    - 2.58333 2.3894
    - 2.59375 2.3883
    - 2.60417 2.3872
    - 2.61458 2.3860
    - 2.62500 2.3849
    - 2.63542 2.3838
    - 2.64583 2.3827
    - 2.65625 2.3815
    - 2.66667 2.3804
    - 2.67708 2.3793
    - 2.68750 2.3782
    - 2.69792 2.3770
    - 2.70833 2.3759
    - 2.71875 2.3748
    - 2.72917 2.3737
    - 2.73958 2.3726
    - 2.75000 2.3714
    - 2.76042 2.3703
    - 2.77083 2.3692
    - 2.78125 2.3681
    - 2.79167 2.3670
    - 2.80208 2.3659
    - 2.81250 2.3647
    - 2.82292 2.3636
    - 2.83333 2.3625
    - 2.84375 2.3614
    - 2.85417 2.3603
    - 2.86458 2.3592
    - 2.87500 2.3581
    - 2.88542 2.3570
    - 2.89583 2.3558
    - 2.90625 2.3547
    - 2.91667 2.3536
    - 2.92708 2.3525
    - 2.93750 2.3514
    - 2.94792 2.3503
    - 2.95833 2.3492
    - 2.96875 2.3481
    - 2.97917 2.3470
    - 2.98958 2.3459
    - 3.00000 2.3448
    - 3.01042 2.3437
    - 3.02083 2.3426
    - 3.03125 2.3414
    - 3.04167 2.3403
    - 3.05208 2.3392
    - 3.06250 2.3381
    - 3.07292 2.3370
    - 3.08333 2.3359
    - 3.09375 2.3348
    - 3.10417 2.3337
    - 3.11458 2.3326
    - 3.12500 2.3316
    - 3.13542 2.3306
    - 3.14583 2.3306
    - 3.15625 2.3339
    - 3.16667 2.3444
    - 3.17708 2.3627
    - 3.18750 2.3870
    - 3.19792 2.4141
    - 3.20833 2.4415
    - 3.21875 2.4673
    - 3.22917 2.4904
    - 3.23958 2.5100
    - 3.25000 2.5258
    - 3.26042 2.5377
    - 3.27083 2.5459
    - 3.28125 2.5509
    - 3.29167 2.5533
    - 3.30208 2.5539
    - 3.31250 2.5534
    - 3.32292 2.5525
    - 3.33333 2.5514
    - 3.34375 2.5502
    - 3.35417 2.5490
    - 3.36458 2.5478
    - 3.37500 2.5466
    - 3.38542 2.5454
    - 3.39583 2.5442
    - 3.40625 2.5430
    - 3.41667 2.5418
    - 3.42708 2.5406
    - 3.43750 2.5394
    - 3.44792 2.5382
    - 3.45833 2.5370
    - 3.46875 2.5358
    - 3.47917 2.5346
    - 3.48958 2.5334
    - 3.50000 2.5322
    - 3.51042 2.5311
    - 3.52083 2.5299
    - 3.53125 2.5287
    - 3.54167 2.5275
    - 3.55208 2.5263
    - 3.56250 2.5251
    - 3.57292 2.5239
    - 3.58333 2.5227
    - 3.59375 2.5215
    - 3.60417 2.5203
    - 3.61458 2.5191
    - 3.62500 2.5180
    - 3.63542 2.5168
    - 3.64583 2.5156
    - 3.65625 2.5144
    - 3.66667 2.5132
    - 3.67708 2.5120
    - 3.68750 2.5108
    - 3.69792 2.5097
    - 3.70833 2.5085
    - 3.71875 2.5073
    - 3.72917 2.5061
    - 3.73958 2.5049
    - 3.75000 2.5038
    - 3.76042 2.5026
    - 3.77083 2.5014
    - 3.78125 2.5002
    - 3.79167 2.4990
    - 3.80208 2.4979
    - 3.81250 2.4967
    - 3.82292 2.4955
    - 3.83333 2.4943
    - 3.84375 2.4931
    - 3.85417 2.4920
    - 3.86458 2.4908
    - 3.87500 2.4896
    - 3.88542 2.4885
    - 3.89583 2.4873
    - 3.90625 2.4861
    - 3.91667 2.4849
    - 3.92708 2.4838
    - 3.93750 2.4826
    - 3.94792 2.4814
    - 3.95833 2.4802
    - 3.96875 2.4791
    - 3.97917 2.4779
    - 3.98958 2.4767
    - 4.00000 2.4756
    - 4.01042 2.4744
    - 4.02083 2.4732
    - 4.03125 2.4721
    - 4.04167 2.4709
    - 4.05208 2.4697
    - 4.06250 2.4686
    - 4.07292 2.4674
    - 4.08333 2.4663
    - 4.09375 2.4651
    - 4.10417 2.4639
    - 4.11458 2.4628
    - 4.12500 2.4616
    - 4.13542 2.4605
    - 4.14583 2.4594
    - 4.15625 2.4589
    - 4.16667 2.4604
    - 4.17708 2.4665
    - 4.18750 2.4788
    - 4.19792 2.4963
    - 4.20833 2.5167
    - 4.21875 2.5377
    - 4.22917 2.5575
    - 4.23958 2.5749
    - 4.25000 2.5892
    - 4.26042 2.6001
    - 4.27083 2.6077
    - 4.28125 2.6123
    - 4.29167 2.6144
    - 4.30208 2.6149
    - 4.31250 2.6144
    - 4.32292 2.6134
    - 4.33333 2.6122
    - 4.34375 2.6110
    - 4.35417 2.6098
    - 4.36458 2.6086
    - 4.37500 2.6073
    - 4.38542 2.6061
    - 4.39583 2.6049
    - 4.40625 2.6037
    - 4.41667 2.6024
    - 4.42708 2.6012
    - 4.43750 2.6000
    - 4.44792 2.5988
    - 4.45833 2.5975
    - 4.46875 2.5963
    - 4.47917 2.5951
    - 4.48958 2.5939
    - 4.50000 2.5926
    - 4.51042 2.5914
    - 4.52083 2.5902
    - 4.53125 2.5890
    - 4.54167 2.5877
    - 4.55208 2.5865
    - 4.56250 2.5853
    - 4.57292 2.5841
    - 4.58333 2.5829
    - 4.59375 2.5817
    - 4.60417 2.5804
    - 4.61458 2.5792
    - 4.62500 2.5780
    - 4.63542 2.5768
    - 4.64583 2.5756
    - 4.65625 2.5744
    - 4.66667 2.5731
    - 4.67708 2.5719
    - 4.68750 2.5707
    - 4.69792 2.5695
    - 4.70833 2.5683
    - 4.71875 2.5671
    - 4.72917 2.5659
    - 4.73958 2.5647
    - 4.75000 2.5635
    - 4.76042 2.5622
    - 4.77083 2.5610
    - 4.78125 2.5598
    - 4.79167 2.5586
    - 4.80208 2.5574
    - 4.81250 2.5562
    - 4.82292 2.5550
    - 4.83333 2.5538
    - 4.84375 2.5526
    - 4.85417 2.5514
    - 4.86458 2.5502
    - 4.87500 2.5490
    - 4.88542 2.5478
    - 4.89583 2.5466
    - 4.90625 2.5454
    - 4.91667 2.5442
    - 4.92708 2.5430
    - 4.93750 2.5418
    - 4.94792 2.5406
    - 4.95833 2.5394
    - 4.96875 2.5382
    - 4.97917 2.5370
    - 4.98958 2.5358
    - 5.00000 2.5346
data: 02-wdf-doubler.csv computed
colors:
  LTspice V: blue
  WDF 64 tick V: red
  WDF 32 tick V: green
notes:
  - mark 2.25
  - mark 4.25
  - text below: ○ is the WDF value at every sample (48 kHz). Red is 64 ticks, green is 32 ticks
```

![Graph](out/graph/02-wdf-vs-spice-results.en-9.svg)

The voltage differences cannot be told apart in Fig. 16, so Fig. 17 plots the difference, WDF minus LTspice.

```graph
# Graph (tommie-fence graph fence)
title: Fig. 17 Voltage doubler, difference (WDF − LTspice)
lang: en
x: Time ms 0..5
y: Difference mV -40..20
data: 02-wdf-doubler-error.csv computed
colors:
  WDF 64 tick mV: red
  WDF 32 tick mV: green
notes:
  - level 0
  - text below: ○ is the difference at every sample.\nRed is 64 ticks, green is 32 ticks. 0 mV is LTspice
```

![Graph](out/graph/02-wdf-vs-spice-results.en-10.svg)

| Time | LTspice | WDF 32 ticks | WDF 64 ticks |
| --- | --- | --- | --- |
| 1 ms | 0.9104 V | 0.9167 V | 0.9130 V |
| 2 ms | 1.9950 V | 1.9919 V | 2.0011 V |
| 4 ms | 2.4756 V | 2.4503 V | 2.4813 V |
| 5 ms | 2.5346 V | 2.5061 V | 2.5398 V |

- At 32 ticks, the largest difference is 31.3 mV (4.25 ms). The difference grows with time, and the WDF output falls lower than LTspice
  (+6 mV at 1 ms, −25 mV at 4 ms). What does not settle within one sample seems to stay in C1 and C2 and pile up at each charge.
- At 64 ticks, the largest difference drops to 9.7 mV (2.13 ms). The difference from the reference computation is 3.7e-2 V at 32 ticks, 1.6e-3 V at 64 ticks, and 1.4e-5 V at 128 ticks.
- Even at 128 ticks, a difference of 10.5 mV from LTspice remains. This is the coarseness of the step: running 256 ticks at 192 kHz (4 times) gives 0.5 mV
  ([tests/test_ltspice.py](../tests/test_ltspice.py)). Raising the sample rate also raised the number of ticks needed for the same precision (6.4 mV at 192 kHz and 128 ticks).
- Why only this circuit needs many ticks has not been looked into yet. Even with the line resistance of the diodes changed to 10 to 2000 Ω, at 32 ticks a difference of 37 mV or more from the reference computation remained.

Verdict: correct at 64 ticks, practical with a condition (△). At 32 ticks a difference of 37 mV from the reference computation remains, and the output falls a little short at each charge.
At 64 ticks the difference from LTspice stays within 9.7 mV (0.37%). It needs twice the FPGA budget (32 ticks).

## Common-emitter amplifier (2SC1815)

A voltage amplifier with one transistor. R1 and R2 put about 1.6 V on the base, and R4 and R5 at the emitter set the current.
C2 shorts R5 for AC, so the AC gain is set roughly by R3 / R4.
The LTspice netlist is [ce-amplifier.cir](../spice/ce-amplifier.cir).

- The transistor is the Toshiba 2SC1815 (GR rank). The model uses, from the 2SC1815-GR SPICE card widely used on the net,
  only the DC part (`Is` `Bf` `Br` `Vaf` `Ikf`). The capacitances (`Cje` `Cjc`), transit times (`Tf` `Tr`) and collector series resistance (`Rc` = 1 Ω) are not included.
  LTspice was given only the same 5 values too.
- The transistor was placed as a part with 3 pins. It looks only at the 3 lines connected to its own pins, and
  solves the voltages of the 2 junctions, base-emitter and base-collector, by Newton's method ([wavesim/bjt.py](../wavesim/bjt.py)).
  It does not solve the equations of the whole circuit, so like the other parts it keeps the form "look only at the lines connected to yourself".
- There are 2 signal sources (the input and the supply Vcc), so the input function of the reference model returns a pair (input, supply).
  A function that returns a single number gives the same value to all voltage sources, as before.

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

![Schematic](out/circuit/02-wdf-vs-spice-results.en-10.svg)

The input is a 1 kHz sine wave of amplitude 50 mV. The supply rises from 0 V to 9 V in the first sample. The quantity watched is the voltage of the collector c.
WDF uses 64 ticks per sample.

```graph
# Graph (tommie-fence graph fence)
title: Fig. 19 CE amplifier, transient response (c voltage)
lang: en
x: Time ms 0..6
y:
  - Input mV -60..60
  - Voltage V 0..9
lines:
  Vs (input) mV: 50*sin(2*pi*x)
  Vcc V: 9
  LTspice V:
    - 0.00000 0.0000
    - 0.01042 4.4999
    - 0.02083 8.9998
    - 0.03125 8.9998
    - 0.04167 8.9998
    - 0.05208 8.9998
    - 0.06250 8.9998
    - 0.07292 8.9998
    - 0.08333 8.9998
    - 0.09375 8.9998
    - 0.10417 8.9998
    - 0.11458 8.9998
    - 0.12500 8.9998
    - 0.13542 8.9998
    - 0.14583 8.9998
    - 0.15625 8.9998
    - 0.16667 8.9998
    - 0.17708 8.9998
    - 0.18750 8.9998
    - 0.19792 8.9998
    - 0.20833 8.9998
    - 0.21875 8.9998
    - 0.22917 8.9997
    - 0.23958 8.9996
    - 0.25000 8.9995
    - 0.26042 8.9993
    - 0.27083 8.9989
    - 0.28125 8.9984
    - 0.29167 8.9974
    - 0.30208 8.9959
    - 0.31250 8.9936
    - 0.32292 8.9900
    - 0.33333 8.9845
    - 0.34375 8.9765
    - 0.35417 8.9647
    - 0.36458 8.9479
    - 0.37500 8.9242
    - 0.38542 8.8921
    - 0.39583 8.8489
    - 0.40625 8.7939
    - 0.41667 8.7243
    - 0.42708 8.6409
    - 0.43750 8.5421
    - 0.44792 8.4307
    - 0.45833 8.3062
    - 0.46875 8.1723
    - 0.47917 8.0294
    - 0.48958 7.8807
    - 0.50000 7.7271
    - 0.51042 7.5706
    - 0.52083 7.4126
    - 0.53125 7.2532
    - 0.54167 7.0950
    - 0.55208 6.9359
    - 0.56250 6.7797
    - 0.57292 6.6223
    - 0.58333 6.4693
    - 0.59375 6.3143
    - 0.60417 6.1645
    - 0.61458 6.0118
    - 0.62500 5.8649
    - 0.63542 5.7141
    - 0.64583 5.5696
    - 0.65625 5.4201
    - 0.66667 5.2774
    - 0.67708 5.1287
    - 0.68750 4.9872
    - 0.69792 4.8389
    - 0.70833 4.6981
    - 0.71875 4.5500
    - 0.72917 4.4097
    - 0.73958 4.2617
    - 0.75000 4.1217
    - 0.76042 3.9741
    - 0.77083 3.8346
    - 0.78125 3.6877
    - 0.79167 3.5491
    - 0.80208 3.4035
    - 0.81250 3.2664
    - 0.82292 3.1229
    - 0.83333 2.9880
    - 0.84375 2.8476
    - 0.85417 2.7158
    - 0.86458 2.5796
    - 0.87500 2.4519
    - 0.88542 2.3211
    - 0.89583 2.1988
    - 0.90625 2.0747
    - 0.91667 1.9588
    - 0.92708 1.8427
    - 0.93750 1.7346
    - 0.94792 1.6278
    - 0.95833 1.5286
    - 0.96875 1.4324
    - 0.97917 1.3434
    - 0.98958 1.2589
    - 1.00000 1.1810
    - 1.01042 1.1094
    - 1.02083 1.0438
    - 1.03125 0.9860
    - 1.04167 0.9334
    - 1.05208 0.8901
    - 1.06250 0.8513
    - 1.07292 0.8231
    - 1.08333 0.7986
    - 1.09375 0.7859
    - 1.10417 0.7761
    - 1.11458 0.7790
    - 1.12500 0.7839
    - 1.13542 0.8024
    - 1.14583 0.8220
    - 1.15625 0.8557
    - 1.16667 0.8897
    - 1.17708 0.9381
    - 1.18750 0.9859
    - 1.19792 1.0483
    - 1.20833 1.1092
    - 1.21875 1.1846
    - 1.22917 1.2577
    - 1.23958 1.3449
    - 1.25000 1.4290
    - 1.26042 1.5266
    - 1.27083 1.6205
    - 1.28125 1.7271
    - 1.29167 1.8294
    - 1.30208 1.9433
    - 1.31250 2.0523
    - 1.32292 2.1718
    - 1.33333 2.2860
    - 1.34375 2.4093
    - 1.35417 2.5269
    - 1.36458 2.6521
    - 1.37500 2.7715
    - 1.38542 2.8967
    - 1.39583 3.0161
    - 1.40625 3.1397
    - 1.41667 3.2574
    - 1.42708 3.3774
    - 1.43750 3.4917
    - 1.44792 3.6067
    - 1.45833 3.7161
    - 1.46875 3.8244
    - 1.47917 3.9275
    - 1.48958 4.0277
    - 1.50000 4.1232
    - 1.51042 4.2142
    - 1.52083 4.3009
    - 1.53125 4.3816
    - 1.54167 4.4585
    - 1.55208 4.5281
    - 1.56250 4.5944
    - 1.57292 4.6521
    - 1.58333 4.7072
    - 1.59375 4.7525
    - 1.60417 4.7960
    - 1.61458 4.8286
    - 1.62500 4.8601
    - 1.63542 4.8799
    - 1.64583 4.8992
    - 1.65625 4.9062
    - 1.66667 4.9134
    - 1.67708 4.9078
    - 1.68750 4.9029
    - 1.69792 4.8851
    - 1.70833 4.8686
    - 1.71875 4.8391
    - 1.72917 4.8114
    - 1.73958 4.7708
    - 1.75000 4.7327
    - 1.76042 4.6819
    - 1.77083 4.6341
    - 1.78125 4.5742
    - 1.79167 4.5178
    - 1.80208 4.4499
    - 1.81250 4.3860
    - 1.82292 4.3116
    - 1.83333 4.2414
    - 1.84375 4.1620
    - 1.85417 4.0871
    - 1.86458 4.0043
    - 1.87500 3.9262
    - 1.88542 3.8417
    - 1.89583 3.7621
    - 1.90625 3.6777
    - 1.91667 3.5982
    - 1.92708 3.5156
    - 1.93750 3.4380
    - 1.94792 3.3592
    - 1.95833 3.2851
    - 1.96875 3.2116
    - 1.97917 3.1427
    - 1.98958 3.0762
    - 2.00000 3.0141
    - 2.01042 2.9561
    - 2.02083 2.9020
    - 2.03125 2.8538
    - 2.04167 2.8092
    - 2.05208 2.7720
    - 2.06250 2.7378
    - 2.07292 2.7125
    - 2.08333 2.6896
    - 2.09375 2.6769
    - 2.10417 2.6659
    - 2.11458 2.6664
    - 2.12500 2.6678
    - 2.13542 2.6815
    - 2.14583 2.6955
    - 2.15625 2.7224
    - 2.16667 2.7489
    - 2.17708 2.7887
    - 2.18750 2.8274
    - 2.19792 2.8797
    - 2.20833 2.9300
    - 2.21875 2.9939
    - 2.22917 3.0551
    - 2.23958 3.1296
    - 2.25000 3.2008
    - 2.26042 3.2847
    - 2.27083 3.3648
    - 2.28125 3.4568
    - 2.29167 3.5444
    - 2.30208 3.6429
    - 2.31250 3.7366
    - 2.32292 3.8402
    - 2.33333 3.9385
    - 2.34375 4.0453
    - 2.35417 4.1466
    - 2.36458 4.2550
    - 2.37500 4.3578
    - 2.38542 4.4659
    - 2.39583 4.5685
    - 2.40625 4.6748
    - 2.41667 4.7756
    - 2.42708 4.8785
    - 2.43750 4.9759
    - 2.44792 5.0738
    - 2.45833 5.1665
    - 2.46875 5.2580
    - 2.47917 5.3446
    - 2.48958 5.4285
    - 2.50000 5.5079
    - 2.51042 5.5831
    - 2.52083 5.6543
    - 2.53125 5.7198
    - 2.54167 5.7819
    - 2.55208 5.8371
    - 2.56250 5.8894
    - 2.57292 5.9337
    - 2.58333 5.9756
    - 2.59375 6.0085
    - 2.60417 6.0397
    - 2.61458 6.0609
    - 2.62500 6.0811
    - 2.63542 6.0905
    - 2.64583 6.0994
    - 2.65625 6.0970
    - 2.66667 6.0947
    - 2.67708 6.0806
    - 2.68750 6.0670
    - 2.69792 6.0414
    - 2.70833 6.0168
    - 2.71875 5.9800
    - 2.72917 5.9448
    - 2.73958 5.8974
    - 2.75000 5.8520
    - 2.76042 5.7946
    - 2.77083 5.7397
    - 2.78125 5.6732
    - 2.79167 5.6096
    - 2.80208 5.5351
    - 2.81250 5.4639
    - 2.82292 5.3826
    - 2.83333 5.3049
    - 2.84375 5.2183
    - 2.85417 5.1356
    - 2.86458 5.0451
    - 2.87500 4.9588
    - 2.88542 4.8662
    - 2.89583 4.7781
    - 2.90625 4.6851
    - 2.91667 4.5967
    - 2.92708 4.5052
    - 2.93750 4.4184
    - 2.94792 4.3302
    - 2.95833 4.2465
    - 2.96875 4.1634
    - 2.97917 4.0846
    - 2.98958 4.0082
    - 3.00000 3.9359
    - 3.01042 3.8677
    - 3.02083 3.8034
    - 3.03125 3.7449
    - 3.04167 3.6899
    - 3.05208 3.6422
    - 3.06250 3.5975
    - 3.07292 3.5617
    - 3.08333 3.5283
    - 3.09375 3.5050
    - 3.10417 3.4836
    - 3.11458 3.4735
    - 3.12500 3.4644
    - 3.13542 3.4676
    - 3.14583 3.4712
    - 3.15625 3.4877
    - 3.16667 3.5039
    - 3.17708 3.5334
    - 3.18750 3.5619
    - 3.19792 3.6039
    - 3.20833 3.6441
    - 3.21875 3.6979
    - 3.22917 3.7492
    - 3.23958 3.8137
    - 3.25000 3.8752
    - 3.26042 3.9492
    - 3.27083 4.0197
    - 3.28125 4.1020
    - 3.29167 4.1802
    - 3.30208 4.2692
    - 3.31250 4.3537
    - 3.32292 4.4478
    - 3.33333 4.5371
    - 3.34375 4.6347
    - 3.35417 4.7272
    - 3.36458 4.8265
    - 3.37500 4.9206
    - 3.38542 5.0201
    - 3.39583 5.1141
    - 3.40625 5.2119
    - 3.41667 5.3044
    - 3.42708 5.3991
    - 3.43750 5.4885
    - 3.44792 5.5784
    - 3.45833 5.6634
    - 3.46875 5.7473
    - 3.47917 5.8265
    - 3.48958 5.9031
    - 3.50000 5.9755
    - 3.51042 6.0439
    - 3.52083 6.1084
    - 3.53125 6.1676
    - 3.54167 6.2236
    - 3.55208 6.2729
    - 3.56250 6.3195
    - 3.57292 6.3584
    - 3.58333 6.3952
    - 3.59375 6.4233
    - 3.60417 6.4499
    - 3.61458 6.4669
    - 3.62500 6.4829
    - 3.63542 6.4887
    - 3.64583 6.4939
    - 3.65625 6.4884
    - 3.66667 6.4829
    - 3.67708 6.4660
    - 3.68750 6.4497
    - 3.69792 6.4217
    - 3.70833 6.3947
    - 3.71875 6.3559
    - 3.72917 6.3184
    - 3.73958 6.2691
    - 3.75000 6.2217
    - 3.76042 6.1625
    - 3.77083 6.1056
    - 3.78125 6.0374
    - 3.79167 5.9718
    - 3.80208 5.8955
    - 3.81250 5.8222
    - 3.82292 5.7389
    - 3.83333 5.6591
    - 3.84375 5.5702
    - 3.85417 5.4852
    - 3.86458 5.3923
    - 3.87500 5.3035
    - 3.88542 5.2084
    - 3.89583 5.1174
    - 3.90625 5.0217
    - 3.91667 4.9304
    - 3.92708 4.8359
    - 3.93750 4.7460
    - 3.94792 4.6546
    - 3.95833 4.5677
    - 3.96875 4.4812
    - 3.97917 4.3991
    - 3.98958 4.3192
    - 4.00000 4.2434
    - 4.01042 4.1717
    - 4.02083 4.1038
    - 4.03125 4.0417
    - 4.04167 3.9830
    - 4.05208 3.9316
    - 4.06250 3.8833
    - 4.07292 3.8437
    - 4.08333 3.8067
    - 4.09375 3.7797
    - 4.10417 3.7546
    - 4.11458 3.7407
    - 4.12500 3.7280
    - 4.13542 3.7275
    - 4.14583 3.7274
    - 4.15625 3.7402
    - 4.16667 3.7528
    - 4.17708 3.7787
    - 4.18750 3.8036
    - 4.19792 3.8420
    - 4.20833 3.8788
    - 4.21875 3.9290
    - 4.22917 3.9769
    - 4.23958 4.0379
    - 4.25000 4.0960
    - 4.26042 4.1667
    - 4.27083 4.2338
    - 4.28125 4.3127
    - 4.29167 4.3876
    - 4.30208 4.4734
    - 4.31250 4.5546
    - 4.32292 4.6456
    - 4.33333 4.7317
    - 4.34375 4.8262
    - 4.35417 4.9156
    - 4.36458 5.0119
    - 4.37500 5.1030
    - 4.38542 5.1994
    - 4.39583 5.2906
    - 4.40625 5.3855
    - 4.41667 5.4751
    - 4.42708 5.5670
    - 4.43750 5.6537
    - 4.44792 5.7409
    - 4.45833 5.8232
    - 4.46875 5.9045
    - 4.47917 5.9813
    - 4.48958 6.0555
    - 4.50000 6.1255
    - 4.51042 6.1915
    - 4.52083 6.2539
    - 4.53125 6.3110
    - 4.54167 6.3648
    - 4.55208 6.4122
    - 4.56250 6.4569
    - 4.57292 6.4941
    - 4.58333 6.5292
    - 4.59375 6.5558
    - 4.60417 6.5808
    - 4.61458 6.5965
    - 4.62500 6.6112
    - 4.63542 6.6158
    - 4.64583 6.6200
    - 4.65625 6.6135
    - 4.66667 6.6070
    - 4.67708 6.5894
    - 4.68750 6.5722
    - 4.69792 6.5436
    - 4.70833 6.5158
    - 4.71875 6.4764
    - 4.72917 6.4384
    - 4.73958 6.3886
    - 4.75000 6.3406
    - 4.76042 6.2810
    - 4.77083 6.2235
    - 4.78125 6.1548
    - 4.79167 6.0886
    - 4.80208 6.0118
    - 4.81250 5.9379
    - 4.82292 5.8541
    - 4.83333 5.7736
    - 4.84375 5.6842
    - 4.85417 5.5984
    - 4.86458 5.5048
    - 4.87500 5.4152
    - 4.88542 5.3193
    - 4.89583 5.2275
    - 4.90625 5.1309
    - 4.91667 5.0387
    - 4.92708 4.9432
    - 4.93750 4.8523
    - 4.94792 4.7599
    - 4.95833 4.6719
    - 4.96875 4.5844
    - 4.97917 4.5011
    - 4.98958 4.4201
    - 5.00000 4.3432
    - 5.01042 4.2703
    - 5.02083 4.2013
    - 5.03125 4.1379
    - 5.04167 4.0781
    - 5.05208 4.0255
    - 5.06250 3.9759
    - 5.07292 3.9352
    - 5.08333 3.8969
    - 5.09375 3.8687
    - 5.10417 3.8423
    - 5.11458 3.8272
    - 5.12500 3.8133
    - 5.13542 3.8115
    - 5.14583 3.8103
    - 5.15625 3.8219
    - 5.16667 3.8333
    - 5.17708 3.8580
    - 5.18750 3.8817
    - 5.19792 3.9189
    - 5.20833 3.9546
    - 5.21875 4.0036
    - 5.22917 4.0504
    - 5.23958 4.1102
    - 5.25000 4.1672
    - 5.26042 4.2367
    - 5.27083 4.3028
    - 5.28125 4.3806
    - 5.29167 4.4544
    - 5.30208 4.5391
    - 5.31250 4.6193
    - 5.32292 4.7092
    - 5.33333 4.7943
    - 5.34375 4.8877
    - 5.35417 4.9761
    - 5.36458 5.0714
    - 5.37500 5.1615
    - 5.38542 5.2570
    - 5.39583 5.3472
    - 5.40625 5.4411
    - 5.41667 5.5299
    - 5.42708 5.6208
    - 5.43750 5.7066
    - 5.44792 5.7929
    - 5.45833 5.8744
    - 5.46875 5.9549
    - 5.47917 6.0308
    - 5.48958 6.1042
    - 5.50000 6.1734
    - 5.51042 6.2388
    - 5.52083 6.3004
    - 5.53125 6.3568
    - 5.54167 6.4099
    - 5.55208 6.4567
    - 5.56250 6.5008
    - 5.57292 6.5375
    - 5.58333 6.5720
    - 5.59375 6.5981
    - 5.60417 6.6226
    - 5.61458 6.6379
    - 5.62500 6.6522
    - 5.63542 6.6564
    - 5.64583 6.6602
    - 5.65625 6.6534
    - 5.66667 6.6466
    - 5.67708 6.6287
    - 5.68750 6.6113
    - 5.69792 6.5825
    - 5.70833 6.5546
    - 5.71875 6.5150
    - 5.72917 6.4768
    - 5.73958 6.4268
    - 5.75000 6.3786
    - 5.76042 6.3189
    - 5.77083 6.2612
    - 5.78125 6.1924
    - 5.79167 6.1261
    - 5.80208 6.0491
    - 5.81250 5.9750
    - 5.82292 5.8910
    - 5.83333 5.8103
    - 5.84375 5.7207
    - 5.85417 5.6347
    - 5.86458 5.5409
    - 5.87500 5.4511
    - 5.88542 5.3549
    - 5.89583 5.2628
    - 5.90625 5.1660
    - 5.91667 5.0734
    - 5.92708 4.9777
    - 5.93750 4.8864
    - 5.94792 4.7937
    - 5.95833 4.7054
    - 5.96875 4.6175
    - 5.97917 4.5339
    - 5.98958 4.4525
    - 6.00000 4.3753
data: 02-wdf-ce-amplifier.csv computed
colors:
  Vcc V: magenta
  LTspice V: blue
  WDF 64 tick V: red
notes:
  - mark 4.14
  - mark 5.65
  - text below: ○ is the WDF value at every sample. The upper panel is the input
```

![Graph](out/graph/02-wdf-vs-spice-results.en-11.svg)

| Time | LTspice | WDF 32 ticks | WDF 64 ticks |
| --- | --- | --- | --- |
| 0.5 ms | 7.7271 V | 7.7295 V | 7.7286 V |
| 1 ms | 1.1810 V | 1.1797 V | 1.1788 V |
| 2 ms | 3.0141 V | 3.0139 V | 3.0131 V |
| 4 ms | 4.2434 V | 4.2436 V | 4.2427 V |
| 6 ms | 4.3753 V | 4.3754 V | 4.3745 V |

- From 4 ms on, c swings between 3.73 V and 6.66 V (LTspice). For the 50 mV input, the gain is about 29 times.
  Right after power-on, the base voltage does not rise until C1 has charged through R1 and R2, so for about 0.4 ms Q1 is off and c stays at 9 V.
  After that c drops to 0.8 V, and as C2 charges it settles by about 4 ms into a swing centered on 5.2 V.
- At 64 ticks, the largest difference from LTspice is 2.2 mV (1.00 ms). The difference from the reference computation is 5.3e-5 V.
- At 32 ticks the difference grows to 25 mV. But it is large only in the first sample after power-on:
  within that one sample, where 9 V comes in at once, the waves do not fully settle.
- Running LTspice with the full card, including the omitted capacitances and transit time, the difference in c is 4 mV. At 1 kHz they have almost no effect.

Verdict: correct and practical (○). At 64 ticks the difference from LTspice is 2.2 mV (0.08% of the 2.93 V swing from 4 ms on), and it shrinks to 0.15 mV in the reference computation with a step 4 times as fine.
Even at 32 ticks, the difference is large only in the first sample after power-on; after that it is 2.5 mV.
However, the transistor runs Newton's method at every tick, so whether it fits into one tick on the FPGA is not checked yet.
The model omits capacitances and transit time, so it can only be used for audio-band signals such as 1 kHz.

## Medium-wave AM radio (2SC1815 superheterodyne)

A radio with 2 transistors that receives NHK Radio 1 in Tokyo (JOAK, 594 kHz).
The tuned circuit at the antenna selects the station, Q1 mixes it with the local oscillator and moves it to the 455 kHz intermediate frequency (IF),
Q2 amplifies the IF, and then a diode detects it. The LTspice netlist is [superhet.cir](../spice/superhet.cir).

- The station wave reaching the antenna is a 594 kHz, 1 mV carrier, 50% modulated by a 5 kHz tone.
- The local oscillator is 1049 kHz (= 594 kHz + 455 kHz) at 0.1 V. It goes into the base of Q1 through C3.
- Q1 and Q2 are 2SC1815. The model is the same as for the amplifier: only the DC part.
- The IF tuned circuit is 100 µH and 1.22 nF (455 kHz), with 22 kΩ in parallel to make the bandwidth about 6 kHz.
- There are 3 signal sources (antenna, local oscillator, supply Vcc). The supply rises from 0 V to 9 V over 50 µs.

```circuit
# Schematic (tommie-fence circuit fence)
title: Fig. 20 Medium-wave AM radio (superhet, two 2SC1815)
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

![Schematic](out/circuit/02-wdf-vs-spice-results.en-11.svg)

One sample was made 20 MHz (50 ns), not 48 kHz. Medium wave (531 to 1602 kHz) cannot be represented at 48 kHz.
One period of the 1049 kHz local oscillator is about 19 samples. WDF uses 64 ticks per sample.
The upper panel is the station wave reaching the antenna (a line joining the peaks and troughs of the carrier), and the lower panel is the audio out after detection.

```graph
# Graph (tommie-fence graph fence)
title: Fig. 21 AM radio — station wave and output (out voltage)
lang: en
x: Time ms 0..0.8
y:
  - Antenna mV -2..2
  - Voltage V 0..4.5
lines:
  NHK Radio 1 594 kHz mV:
    - 0.00000 0.000
    - 0.00042 1.007
    - 0.00126 -1.020
    - 0.00210 1.033
    - 0.00295 -1.046
    - 0.00379 1.059
    - 0.00463 -1.072
    - 0.00547 1.086
    - 0.00631 -1.099
    - 0.00715 1.111
    - 0.00800 -1.124
    - 0.00884 1.137
    - 0.00968 -1.150
    - 0.01052 1.162
    - 0.01136 -1.175
    - 0.01221 1.187
    - 0.01305 -1.199
    - 0.01389 1.211
    - 0.01473 -1.223
    - 0.01557 1.235
    - 0.01641 -1.247
    - 0.01726 1.258
    - 0.01810 -1.269
    - 0.01894 1.280
    - 0.01978 -1.291
    - 0.02062 1.302
    - 0.02146 -1.312
    - 0.02231 1.322
    - 0.02315 -1.332
    - 0.02399 1.342
    - 0.02483 -1.352
    - 0.02567 1.361
    - 0.02652 -1.370
    - 0.02736 1.379
    - 0.02820 -1.387
    - 0.02904 1.395
    - 0.02988 -1.403
    - 0.03072 1.411
    - 0.03157 -1.418
    - 0.03241 1.426
    - 0.03325 -1.432
    - 0.03409 1.439
    - 0.03493 -1.445
    - 0.03577 1.451
    - 0.03662 -1.456
    - 0.03746 1.462
    - 0.03830 -1.467
    - 0.03914 1.471
    - 0.03998 -1.475
    - 0.04082 1.479
    - 0.04167 -1.483
    - 0.04251 1.486
    - 0.04335 -1.489
    - 0.04419 1.492
    - 0.04503 -1.494
    - 0.04588 1.496
    - 0.04672 -1.497
    - 0.04756 1.499
    - 0.04840 -1.499
    - 0.04924 1.500
    - 0.05008 -1.500
    - 0.05093 1.500
    - 0.05177 -1.499
    - 0.05261 1.498
    - 0.05345 -1.497
    - 0.05429 1.495
    - 0.05513 -1.494
    - 0.05598 1.491
    - 0.05682 -1.489
    - 0.05766 1.486
    - 0.05850 -1.482
    - 0.05934 1.479
    - 0.06019 -1.475
    - 0.06103 1.470
    - 0.06187 -1.466
    - 0.06271 1.461
    - 0.06355 -1.455
    - 0.06439 1.450
    - 0.06524 -1.444
    - 0.06608 1.438
    - 0.06692 -1.431
    - 0.06776 1.424
    - 0.06860 -1.417
    - 0.06944 1.410
    - 0.07029 -1.402
    - 0.07113 1.394
    - 0.07197 -1.386
    - 0.07281 1.377
    - 0.07365 -1.368
    - 0.07449 1.359
    - 0.07534 -1.350
    - 0.07618 1.340
    - 0.07702 -1.330
    - 0.07786 1.320
    - 0.07870 -1.310
    - 0.07955 1.300
    - 0.08039 -1.289
    - 0.08123 1.278
    - 0.08207 -1.267
    - 0.08291 1.256
    - 0.08375 -1.244
    - 0.08460 1.233
    - 0.08544 -1.221
    - 0.08628 1.209
    - 0.08712 -1.197
    - 0.08796 1.185
    - 0.08880 -1.172
    - 0.08965 1.160
    - 0.09049 -1.147
    - 0.09133 1.135
    - 0.09217 -1.122
    - 0.09301 1.109
    - 0.09386 -1.096
    - 0.09470 1.083
    - 0.09554 -1.070
    - 0.09638 1.057
    - 0.09722 -1.044
    - 0.09806 1.030
    - 0.09891 -1.017
    - 0.09975 1.004
    - 0.10059 -0.991
    - 0.10143 0.978
    - 0.10227 -0.964
    - 0.10311 0.951
    - 0.10396 -0.938
    - 0.10480 0.925
    - 0.10564 -0.912
    - 0.10648 0.899
    - 0.10732 -0.886
    - 0.10816 0.873
    - 0.10901 -0.860
    - 0.10985 0.848
    - 0.11069 -0.835
    - 0.11153 0.823
    - 0.11237 -0.810
    - 0.11322 0.798
    - 0.11406 -0.786
    - 0.11490 0.774
    - 0.11574 -0.763
    - 0.11658 0.751
    - 0.11742 -0.740
    - 0.11827 0.729
    - 0.11911 -0.718
    - 0.11995 0.707
    - 0.12079 -0.696
    - 0.12163 0.686
    - 0.12247 -0.676
    - 0.12332 0.666
    - 0.12416 -0.656
    - 0.12500 0.646
    - 0.12584 -0.637
    - 0.12668 0.628
    - 0.12753 -0.620
    - 0.12837 0.611
    - 0.12921 -0.603
    - 0.13005 0.595
    - 0.13089 -0.587
    - 0.13173 0.580
    - 0.13258 -0.573
    - 0.13342 0.566
    - 0.13426 -0.560
    - 0.13510 0.554
    - 0.13594 -0.548
    - 0.13678 0.542
    - 0.13763 -0.537
    - 0.13847 0.532
    - 0.13931 -0.528
    - 0.14015 0.524
    - 0.14099 -0.520
    - 0.14184 0.516
    - 0.14268 -0.513
    - 0.14352 0.510
    - 0.14436 -0.508
    - 0.14520 0.506
    - 0.14604 -0.504
    - 0.14689 0.502
    - 0.14773 -0.501
    - 0.14857 0.501
    - 0.14941 -0.500
    - 0.15025 0.500
    - 0.15109 -0.500
    - 0.15194 0.501
    - 0.15278 -0.502
    - 0.15362 0.503
    - 0.15446 -0.505
    - 0.15530 0.507
    - 0.15614 -0.509
    - 0.15699 0.512
    - 0.15783 -0.515
    - 0.15867 0.518
    - 0.15951 -0.522
    - 0.16035 0.526
    - 0.16120 -0.531
    - 0.16204 0.535
    - 0.16288 -0.540
    - 0.16372 0.546
    - 0.16456 -0.551
    - 0.16540 0.557
    - 0.16625 -0.564
    - 0.16709 0.570
    - 0.16793 -0.577
    - 0.16877 0.584
    - 0.16961 -0.592
    - 0.17045 0.600
    - 0.17130 -0.608
    - 0.17214 0.616
    - 0.17298 -0.625
    - 0.17382 0.634
    - 0.17466 -0.643
    - 0.17551 0.652
    - 0.17635 -0.662
    - 0.17719 0.672
    - 0.17803 -0.682
    - 0.17887 0.692
    - 0.17971 -0.702
    - 0.18056 0.713
    - 0.18140 -0.724
    - 0.18224 0.735
    - 0.18308 -0.747
    - 0.18392 0.758
    - 0.18476 -0.770
    - 0.18561 0.782
    - 0.18645 -0.793
    - 0.18729 0.806
    - 0.18813 -0.818
    - 0.18897 0.830
    - 0.18981 -0.843
    - 0.19066 0.855
    - 0.19150 -0.868
    - 0.19234 0.881
    - 0.19318 -0.894
    - 0.19402 0.907
    - 0.19487 -0.920
    - 0.19571 0.933
    - 0.19655 -0.946
    - 0.19739 0.959
    - 0.19823 -0.972
    - 0.19907 0.985
    - 0.19992 -0.999
    - 0.20076 1.012
    - 0.20160 -1.025
    - 0.20244 1.038
    - 0.20328 -1.051
    - 0.20412 1.065
    - 0.20497 -1.078
    - 0.20581 1.091
    - 0.20665 -1.104
    - 0.20749 1.117
    - 0.20833 -1.129
    - 0.20918 1.142
    - 0.21002 -1.155
    - 0.21086 1.167
    - 0.21170 -1.180
    - 0.21254 1.192
    - 0.21338 -1.204
    - 0.21423 1.216
    - 0.21507 -1.228
    - 0.21591 1.240
    - 0.21675 -1.251
    - 0.21759 1.262
    - 0.21843 -1.274
    - 0.21928 1.285
    - 0.22012 -1.295
    - 0.22096 1.306
    - 0.22180 -1.316
    - 0.22264 1.326
    - 0.22348 -1.336
    - 0.22433 1.346
    - 0.22517 -1.355
    - 0.22601 1.365
    - 0.22685 -1.374
    - 0.22769 1.382
    - 0.22854 -1.391
    - 0.22938 1.399
    - 0.23022 -1.407
    - 0.23106 1.414
    - 0.23190 -1.421
    - 0.23274 1.428
    - 0.23359 -1.435
    - 0.23443 1.441
    - 0.23527 -1.447
    - 0.23611 1.453
    - 0.23695 -1.459
    - 0.23779 1.464
    - 0.23864 -1.468
    - 0.23948 1.473
    - 0.24032 -1.477
    - 0.24116 1.481
    - 0.24200 -1.484
    - 0.24285 1.487
    - 0.24369 -1.490
    - 0.24453 1.493
    - 0.24537 -1.495
    - 0.24621 1.496
    - 0.24705 -1.498
    - 0.24790 1.499
    - 0.24874 -1.500
    - 0.24958 1.500
    - 0.25042 -1.500
    - 0.25126 1.500
    - 0.25210 -1.499
    - 0.25295 1.498
    - 0.25379 -1.496
    - 0.25463 1.495
    - 0.25547 -1.493
    - 0.25631 1.490
    - 0.25715 -1.487
    - 0.25800 1.484
    - 0.25884 -1.481
    - 0.25968 1.477
    - 0.26052 -1.473
    - 0.26136 1.468
    - 0.26221 -1.464
    - 0.26305 1.459
    - 0.26389 -1.453
    - 0.26473 1.447
    - 0.26557 -1.441
    - 0.26641 1.435
    - 0.26726 -1.428
    - 0.26810 1.421
    - 0.26894 -1.414
    - 0.26978 1.407
    - 0.27062 -1.399
    - 0.27146 1.391
    - 0.27231 -1.382
    - 0.27315 1.374
    - 0.27399 -1.365
    - 0.27483 1.355
    - 0.27567 -1.346
    - 0.27652 1.336
    - 0.27736 -1.326
    - 0.27820 1.316
    - 0.27904 -1.306
    - 0.27988 1.295
    - 0.28072 -1.285
    - 0.28157 1.274
    - 0.28241 -1.262
    - 0.28325 1.251
    - 0.28409 -1.240
    - 0.28493 1.228
    - 0.28577 -1.216
    - 0.28662 1.204
    - 0.28746 -1.192
    - 0.28830 1.180
    - 0.28914 -1.167
    - 0.28998 1.155
    - 0.29082 -1.142
    - 0.29167 1.129
    - 0.29251 -1.117
    - 0.29335 1.104
    - 0.29419 -1.091
    - 0.29503 1.078
    - 0.29588 -1.065
    - 0.29672 1.051
    - 0.29756 -1.038
    - 0.29840 1.025
    - 0.29924 -1.012
    - 0.30008 0.999
    - 0.30093 -0.985
    - 0.30177 0.972
    - 0.30261 -0.959
    - 0.30345 0.946
    - 0.30429 -0.933
    - 0.30513 0.920
    - 0.30598 -0.907
    - 0.30682 0.894
    - 0.30766 -0.881
    - 0.30850 0.868
    - 0.30934 -0.855
    - 0.31019 0.843
    - 0.31103 -0.830
    - 0.31187 0.818
    - 0.31271 -0.806
    - 0.31355 0.793
    - 0.31439 -0.782
    - 0.31524 0.770
    - 0.31608 -0.758
    - 0.31692 0.747
    - 0.31776 -0.735
    - 0.31860 0.724
    - 0.31944 -0.713
    - 0.32029 0.702
    - 0.32113 -0.692
    - 0.32197 0.682
    - 0.32281 -0.672
    - 0.32365 0.662
    - 0.32449 -0.652
    - 0.32534 0.643
    - 0.32618 -0.634
    - 0.32702 0.625
    - 0.32786 -0.616
    - 0.32870 0.608
    - 0.32955 -0.600
    - 0.33039 0.592
    - 0.33123 -0.584
    - 0.33207 0.577
    - 0.33291 -0.570
    - 0.33375 0.564
    - 0.33460 -0.557
    - 0.33544 0.551
    - 0.33628 -0.546
    - 0.33712 0.540
    - 0.33796 -0.535
    - 0.33880 0.531
    - 0.33965 -0.526
    - 0.34049 0.522
    - 0.34133 -0.518
    - 0.34217 0.515
    - 0.34301 -0.512
    - 0.34386 0.509
    - 0.34470 -0.507
    - 0.34554 0.505
    - 0.34638 -0.503
    - 0.34722 0.502
    - 0.34806 -0.501
    - 0.34891 0.500
    - 0.34975 -0.500
    - 0.35059 0.500
    - 0.35143 -0.501
    - 0.35227 0.501
    - 0.35311 -0.502
    - 0.35396 0.504
    - 0.35480 -0.506
    - 0.35564 0.508
    - 0.35648 -0.510
    - 0.35732 0.513
    - 0.35816 -0.516
    - 0.35901 0.520
    - 0.35985 -0.524
    - 0.36069 0.528
    - 0.36153 -0.532
    - 0.36237 0.537
    - 0.36322 -0.542
    - 0.36406 0.548
    - 0.36490 -0.554
    - 0.36574 0.560
    - 0.36658 -0.566
    - 0.36742 0.573
    - 0.36827 -0.580
    - 0.36911 0.587
    - 0.36995 -0.595
    - 0.37079 0.603
    - 0.37163 -0.611
    - 0.37247 0.620
    - 0.37332 -0.628
    - 0.37416 0.637
    - 0.37500 -0.646
    - 0.37584 0.656
    - 0.37668 -0.666
    - 0.37753 0.676
    - 0.37837 -0.686
    - 0.37921 0.696
    - 0.38005 -0.707
    - 0.38089 0.718
    - 0.38173 -0.729
    - 0.38258 0.740
    - 0.38342 -0.751
    - 0.38426 0.763
    - 0.38510 -0.774
    - 0.38594 0.786
    - 0.38678 -0.798
    - 0.38763 0.810
    - 0.38847 -0.823
    - 0.38931 0.835
    - 0.39015 -0.848
    - 0.39099 0.860
    - 0.39184 -0.873
    - 0.39268 0.886
    - 0.39352 -0.899
    - 0.39436 0.912
    - 0.39520 -0.925
    - 0.39604 0.938
    - 0.39689 -0.951
    - 0.39773 0.964
    - 0.39857 -0.978
    - 0.39941 0.991
    - 0.40025 -1.004
    - 0.40109 1.017
    - 0.40194 -1.030
    - 0.40278 1.044
    - 0.40362 -1.057
    - 0.40446 1.070
    - 0.40530 -1.083
    - 0.40614 1.096
    - 0.40699 -1.109
    - 0.40783 1.122
    - 0.40867 -1.135
    - 0.40951 1.147
    - 0.41035 -1.160
    - 0.41120 1.172
    - 0.41204 -1.185
    - 0.41288 1.197
    - 0.41372 -1.209
    - 0.41456 1.221
    - 0.41540 -1.233
    - 0.41625 1.244
    - 0.41709 -1.256
    - 0.41793 1.267
    - 0.41877 -1.278
    - 0.41961 1.289
    - 0.42045 -1.300
    - 0.42130 1.310
    - 0.42214 -1.320
    - 0.42298 1.330
    - 0.42382 -1.340
    - 0.42466 1.350
    - 0.42551 -1.359
    - 0.42635 1.368
    - 0.42719 -1.377
    - 0.42803 1.386
    - 0.42887 -1.394
    - 0.42971 1.402
    - 0.43056 -1.410
    - 0.43140 1.417
    - 0.43224 -1.424
    - 0.43308 1.431
    - 0.43392 -1.438
    - 0.43476 1.444
    - 0.43561 -1.450
    - 0.43645 1.455
    - 0.43729 -1.461
    - 0.43813 1.466
    - 0.43897 -1.470
    - 0.43981 1.475
    - 0.44066 -1.479
    - 0.44150 1.482
    - 0.44234 -1.486
    - 0.44318 1.489
    - 0.44402 -1.491
    - 0.44487 1.494
    - 0.44571 -1.495
    - 0.44655 1.497
    - 0.44739 -1.498
    - 0.44823 1.499
    - 0.44907 -1.500
    - 0.44992 1.500
    - 0.45076 -1.500
    - 0.45160 1.499
    - 0.45244 -1.499
    - 0.45328 1.497
    - 0.45412 -1.496
    - 0.45497 1.494
    - 0.45581 -1.492
    - 0.45665 1.489
    - 0.45749 -1.486
    - 0.45833 1.483
    - 0.45918 -1.479
    - 0.46002 1.475
    - 0.46086 -1.471
    - 0.46170 1.467
    - 0.46254 -1.462
    - 0.46338 1.456
    - 0.46423 -1.451
    - 0.46507 1.445
    - 0.46591 -1.439
    - 0.46675 1.432
    - 0.46759 -1.426
    - 0.46843 1.418
    - 0.46928 -1.411
    - 0.47012 1.403
    - 0.47096 -1.395
    - 0.47180 1.387
    - 0.47264 -1.379
    - 0.47348 1.370
    - 0.47433 -1.361
    - 0.47517 1.352
    - 0.47601 -1.342
    - 0.47685 1.332
    - 0.47769 -1.322
    - 0.47854 1.312
    - 0.47938 -1.302
    - 0.48022 1.291
    - 0.48106 -1.280
    - 0.48190 1.269
    - 0.48274 -1.258
    - 0.48359 1.247
    - 0.48443 -1.235
    - 0.48527 1.223
    - 0.48611 -1.211
    - 0.48695 1.199
    - 0.48779 -1.187
    - 0.48864 1.175
    - 0.48948 -1.162
    - 0.49032 1.150
    - 0.49116 -1.137
    - 0.49200 1.124
    - 0.49285 -1.111
    - 0.49369 1.099
    - 0.49453 -1.086
    - 0.49537 1.072
    - 0.49621 -1.059
    - 0.49705 1.046
    - 0.49790 -1.033
    - 0.49874 1.020
    - 0.49958 -1.007
    - 0.50042 0.993
    - 0.50126 -0.980
    - 0.50210 0.967
    - 0.50295 -0.954
    - 0.50379 0.941
    - 0.50463 -0.928
    - 0.50547 0.914
    - 0.50631 -0.901
    - 0.50715 0.889
    - 0.50800 -0.876
    - 0.50884 0.863
    - 0.50968 -0.850
    - 0.51052 0.838
    - 0.51136 -0.825
    - 0.51221 0.813
    - 0.51305 -0.801
    - 0.51389 0.789
    - 0.51473 -0.777
    - 0.51557 0.765
    - 0.51641 -0.753
    - 0.51726 0.742
    - 0.51810 -0.731
    - 0.51894 0.720
    - 0.51978 -0.709
    - 0.52062 0.698
    - 0.52146 -0.688
    - 0.52231 0.678
    - 0.52315 -0.668
    - 0.52399 0.658
    - 0.52483 -0.648
    - 0.52567 0.639
    - 0.52652 -0.630
    - 0.52736 0.621
    - 0.52820 -0.613
    - 0.52904 0.605
    - 0.52988 -0.597
    - 0.53072 0.589
    - 0.53157 -0.582
    - 0.53241 0.574
    - 0.53325 -0.568
    - 0.53409 0.561
    - 0.53493 -0.555
    - 0.53577 0.549
    - 0.53662 -0.544
    - 0.53746 0.538
    - 0.53830 -0.533
    - 0.53914 0.529
    - 0.53998 -0.525
    - 0.54082 0.521
    - 0.54167 -0.517
    - 0.54251 0.514
    - 0.54335 -0.511
    - 0.54419 0.508
    - 0.54503 -0.506
    - 0.54588 0.504
    - 0.54672 -0.503
    - 0.54756 0.501
    - 0.54840 -0.501
    - 0.54924 0.500
    - 0.55008 -0.500
    - 0.55093 0.500
    - 0.55177 -0.501
    - 0.55261 0.502
    - 0.55345 -0.503
    - 0.55429 0.505
    - 0.55513 -0.506
    - 0.55598 0.509
    - 0.55682 -0.511
    - 0.55766 0.514
    - 0.55850 -0.518
    - 0.55934 0.521
    - 0.56019 -0.525
    - 0.56103 0.530
    - 0.56187 -0.534
    - 0.56271 0.539
    - 0.56355 -0.545
    - 0.56439 0.550
    - 0.56524 -0.556
    - 0.56608 0.562
    - 0.56692 -0.569
    - 0.56776 0.576
    - 0.56860 -0.583
    - 0.56944 0.590
    - 0.57029 -0.598
    - 0.57113 0.606
    - 0.57197 -0.614
    - 0.57281 0.623
    - 0.57365 -0.632
    - 0.57449 0.641
    - 0.57534 -0.650
    - 0.57618 0.660
    - 0.57702 -0.670
    - 0.57786 0.680
    - 0.57870 -0.690
    - 0.57955 0.700
    - 0.58039 -0.711
    - 0.58123 0.722
    - 0.58207 -0.733
    - 0.58291 0.744
    - 0.58375 -0.756
    - 0.58460 0.767
    - 0.58544 -0.779
    - 0.58628 0.791
    - 0.58712 -0.803
    - 0.58796 0.815
    - 0.58880 -0.828
    - 0.58965 0.840
    - 0.59049 -0.853
    - 0.59133 0.865
    - 0.59217 -0.878
    - 0.59301 0.891
    - 0.59386 -0.904
    - 0.59470 0.917
    - 0.59554 -0.930
    - 0.59638 0.943
    - 0.59722 -0.956
    - 0.59806 0.970
    - 0.59891 -0.983
    - 0.59975 0.996
    - 0.60059 -1.009
    - 0.60143 1.022
    - 0.60227 -1.036
    - 0.60311 1.049
    - 0.60396 -1.062
    - 0.60480 1.075
    - 0.60564 -1.088
    - 0.60648 1.101
    - 0.60732 -1.114
    - 0.60816 1.127
    - 0.60901 -1.140
    - 0.60985 1.152
    - 0.61069 -1.165
    - 0.61153 1.177
    - 0.61237 -1.190
    - 0.61322 1.202
    - 0.61406 -1.214
    - 0.61490 1.226
    - 0.61574 -1.237
    - 0.61658 1.249
    - 0.61742 -1.260
    - 0.61827 1.271
    - 0.61911 -1.282
    - 0.61995 1.293
    - 0.62079 -1.304
    - 0.62163 1.314
    - 0.62247 -1.324
    - 0.62332 1.334
    - 0.62416 -1.344
    - 0.62500 1.354
    - 0.62584 -1.363
    - 0.62668 1.372
    - 0.62753 -1.380
    - 0.62837 1.389
    - 0.62921 -1.397
    - 0.63005 1.405
    - 0.63089 -1.413
    - 0.63173 1.420
    - 0.63258 -1.427
    - 0.63342 1.434
    - 0.63426 -1.440
    - 0.63510 1.446
    - 0.63594 -1.452
    - 0.63678 1.458
    - 0.63763 -1.463
    - 0.63847 1.468
    - 0.63931 -1.472
    - 0.64015 1.476
    - 0.64099 -1.480
    - 0.64184 1.484
    - 0.64268 -1.487
    - 0.64352 1.490
    - 0.64436 -1.492
    - 0.64520 1.494
    - 0.64604 -1.496
    - 0.64689 1.498
    - 0.64773 -1.499
    - 0.64857 1.499
    - 0.64941 -1.500
    - 0.65025 1.500
    - 0.65109 -1.500
    - 0.65194 1.499
    - 0.65278 -1.498
    - 0.65362 1.497
    - 0.65446 -1.495
    - 0.65530 1.493
    - 0.65614 -1.491
    - 0.65699 1.488
    - 0.65783 -1.485
    - 0.65867 1.482
    - 0.65951 -1.478
    - 0.66035 1.474
    - 0.66120 -1.469
    - 0.66204 1.465
    - 0.66288 -1.460
    - 0.66372 1.454
    - 0.66456 -1.449
    - 0.66540 1.443
    - 0.66625 -1.436
    - 0.66709 1.430
    - 0.66793 -1.423
    - 0.66877 1.416
    - 0.66961 -1.408
    - 0.67045 1.400
    - 0.67130 -1.392
    - 0.67214 1.384
    - 0.67298 -1.375
    - 0.67382 1.366
    - 0.67466 -1.357
    - 0.67551 1.348
    - 0.67635 -1.338
    - 0.67719 1.328
    - 0.67803 -1.318
    - 0.67887 1.308
    - 0.67971 -1.298
    - 0.68056 1.287
    - 0.68140 -1.276
    - 0.68224 1.265
    - 0.68308 -1.253
    - 0.68392 1.242
    - 0.68476 -1.230
    - 0.68561 1.218
    - 0.68645 -1.207
    - 0.68729 1.194
    - 0.68813 -1.182
    - 0.68897 1.170
    - 0.68981 -1.157
    - 0.69066 1.145
    - 0.69150 -1.132
    - 0.69234 1.119
    - 0.69318 -1.106
    - 0.69402 1.093
    - 0.69487 -1.080
    - 0.69571 1.067
    - 0.69655 -1.054
    - 0.69739 1.041
    - 0.69823 -1.028
    - 0.69907 1.015
    - 0.69992 -1.001
    - 0.70076 0.988
    - 0.70160 -0.975
    - 0.70244 0.962
    - 0.70328 -0.949
    - 0.70412 0.935
    - 0.70497 -0.922
    - 0.70581 0.909
    - 0.70665 -0.896
    - 0.70749 0.883
    - 0.70833 -0.871
    - 0.70918 0.858
    - 0.71002 -0.845
    - 0.71086 0.833
    - 0.71170 -0.820
    - 0.71254 0.808
    - 0.71338 -0.796
    - 0.71423 0.784
    - 0.71507 -0.772
    - 0.71591 0.760
    - 0.71675 -0.749
    - 0.71759 0.738
    - 0.71843 -0.726
    - 0.71928 0.715
    - 0.72012 -0.705
    - 0.72096 0.694
    - 0.72180 -0.684
    - 0.72264 0.674
    - 0.72348 -0.664
    - 0.72433 0.654
    - 0.72517 -0.645
    - 0.72601 0.635
    - 0.72685 -0.626
    - 0.72769 0.618
    - 0.72854 -0.609
    - 0.72938 0.601
    - 0.73022 -0.593
    - 0.73106 0.586
    - 0.73190 -0.579
    - 0.73274 0.572
    - 0.73359 -0.565
    - 0.73443 0.559
    - 0.73527 -0.553
    - 0.73611 0.547
    - 0.73695 -0.541
    - 0.73779 0.536
    - 0.73864 -0.532
    - 0.73948 0.527
    - 0.74032 -0.523
    - 0.74116 0.519
    - 0.74200 -0.516
    - 0.74285 0.513
    - 0.74369 -0.510
    - 0.74453 0.507
    - 0.74537 -0.505
    - 0.74621 0.504
    - 0.74705 -0.502
    - 0.74790 0.501
    - 0.74874 -0.500
    - 0.74958 0.500
    - 0.75042 -0.500
    - 0.75126 0.500
    - 0.75210 -0.501
    - 0.75295 0.502
    - 0.75379 -0.504
    - 0.75463 0.505
    - 0.75547 -0.507
    - 0.75631 0.510
    - 0.75715 -0.513
    - 0.75800 0.516
    - 0.75884 -0.519
    - 0.75968 0.523
    - 0.76052 -0.527
    - 0.76136 0.532
    - 0.76221 -0.536
    - 0.76305 0.541
    - 0.76389 -0.547
    - 0.76473 0.553
    - 0.76557 -0.559
    - 0.76641 0.565
    - 0.76726 -0.572
    - 0.76810 0.579
    - 0.76894 -0.586
    - 0.76978 0.593
    - 0.77062 -0.601
    - 0.77146 0.609
    - 0.77231 -0.618
    - 0.77315 0.626
    - 0.77399 -0.635
    - 0.77483 0.645
    - 0.77567 -0.654
    - 0.77652 0.664
    - 0.77736 -0.674
    - 0.77820 0.684
    - 0.77904 -0.694
    - 0.77988 0.705
    - 0.78072 -0.715
    - 0.78157 0.726
    - 0.78241 -0.738
    - 0.78325 0.749
    - 0.78409 -0.760
    - 0.78493 0.772
    - 0.78577 -0.784
    - 0.78662 0.796
    - 0.78746 -0.808
    - 0.78830 0.820
    - 0.78914 -0.833
    - 0.78998 0.845
    - 0.79082 -0.858
    - 0.79167 0.871
    - 0.79251 -0.883
    - 0.79335 0.896
    - 0.79419 -0.909
    - 0.79503 0.922
    - 0.79588 -0.935
    - 0.79672 0.949
    - 0.79756 -0.962
    - 0.79840 0.975
    - 0.79924 -0.988
  LTspice V:
    - 0.0000 0.0000
    - 0.0025 0.0069
    - 0.0050 0.2271
    - 0.0075 0.4918
    - 0.0100 0.7747
    - 0.0125 1.0468
    - 0.0150 1.3057
    - 0.0175 1.5530
    - 0.0200 1.7916
    - 0.0225 2.0236
    - 0.0250 2.2495
    - 0.0275 2.4684
    - 0.0300 2.6792
    - 0.0325 2.8823
    - 0.0350 3.0938
    - 0.0375 3.2522
    - 0.0400 3.5383
    - 0.0425 3.6629
    - 0.0450 3.8597
    - 0.0475 4.0277
    - 0.0500 4.1559
    - 0.0525 4.2782
    - 0.0550 4.4237
    - 0.0575 4.3107
    - 0.0600 4.1084
    - 0.0625 4.2295
    - 0.0650 4.2096
    - 0.0675 4.0118
    - 0.0700 4.0258
    - 0.0725 4.1722
    - 0.0750 4.0280
    - 0.0775 4.1975
    - 0.0800 4.1097
    - 0.0825 3.9003
    - 0.0850 4.0188
    - 0.0875 4.0143
    - 0.0900 3.9529
    - 0.0925 4.0867
    - 0.0950 3.8938
    - 0.0975 3.7476
    - 0.1000 3.8911
    - 0.1025 3.7585
    - 0.1050 3.5652
    - 0.1075 3.7675
    - 0.1100 3.5970
    - 0.1125 3.5506
    - 0.1150 3.5816
    - 0.1175 3.3977
    - 0.1200 3.2442
    - 0.1225 3.3321
    - 0.1250 3.1740
    - 0.1275 3.2169
    - 0.1300 3.1185
    - 0.1325 2.9571
    - 0.1350 2.8968
    - 0.1375 2.8828
    - 0.1400 2.7336
    - 0.1425 2.5995
    - 0.1450 2.6313
    - 0.1475 2.4951
    - 0.1500 2.4937
    - 0.1525 2.3825
    - 0.1550 2.2591
    - 0.1575 2.2116
    - 0.1600 2.1699
    - 0.1625 2.0610
    - 0.1650 2.0792
    - 0.1675 1.9718
    - 0.1700 1.8700
    - 0.1725 1.8765
    - 0.1750 1.7831
    - 0.1775 1.6907
    - 0.1800 1.7133
    - 0.1825 1.6313
    - 0.1850 1.5927
    - 0.1875 1.6101
    - 0.1900 1.5268
    - 0.1925 1.4549
    - 0.1950 1.5202
    - 0.1975 1.4425
    - 0.2000 1.5232
    - 0.2025 1.4583
    - 0.2050 1.3829
    - 0.2075 1.4557
    - 0.2100 1.4506
    - 0.2125 1.3755
    - 0.2150 1.3983
    - 0.2175 1.4725
    - 0.2200 1.4302
    - 0.2225 1.5821
    - 0.2250 1.5043
    - 0.2275 1.4305
    - 0.2300 1.6093
    - 0.2325 1.5644
    - 0.2350 1.6676
    - 0.2375 1.7467
    - 0.2400 1.6564
    - 0.2425 1.7180
    - 0.2450 1.8355
    - 0.2475 1.7415
    - 0.2500 1.7094
    - 0.2525 1.9066
    - 0.2550 1.8234
    - 0.2575 2.0440
    - 0.2600 2.0129
    - 0.2625 1.9090
    - 0.2650 2.0440
    - 0.2675 2.0972
    - 0.2700 1.9889
    - 0.2725 2.2599
    - 0.2750 2.1453
    - 0.2775 2.0622
    - 0.2800 2.2610
    - 0.2825 2.1695
    - 0.2850 2.0583
    - 0.2875 2.2119
    - 0.2900 2.1921
    - 0.2925 2.2316
    - 0.2950 2.2969
    - 0.2975 2.1782
    - 0.3000 2.0994
    - 0.3025 2.2323
    - 0.3050 2.1196
    - 0.3075 2.1876
    - 0.3100 2.1506
    - 0.3125 2.0392
    - 0.3150 2.0694
    - 0.3175 2.0637
    - 0.3200 1.9568
    - 0.3225 1.8808
    - 0.3250 1.9441
    - 0.3275 1.8441
    - 0.3300 1.8864
    - 0.3325 1.7923
    - 0.3350 1.6994
    - 0.3375 1.6931
    - 0.3400 1.6404
    - 0.3425 1.5554
    - 0.3450 1.5858
    - 0.3475 1.5037
    - 0.3500 1.4263
    - 0.3525 1.4299
    - 0.3550 1.3563
    - 0.3575 1.2860
    - 0.3600 1.2654
    - 0.3625 1.2063
    - 0.3650 1.1650
    - 0.3675 1.1470
    - 0.3700 1.0876
    - 0.3725 1.0338
    - 0.3750 1.0499
    - 0.3775 0.9956
    - 0.3800 0.9799
    - 0.3825 0.9618
    - 0.3850 0.9120
    - 0.3875 0.9259
    - 0.3900 0.8998
    - 0.3925 0.8532
    - 0.3950 0.8518
    - 0.3975 0.8903
    - 0.4000 0.8543
    - 0.4025 0.9502
    - 0.4050 0.9016
    - 0.4075 0.8559
    - 0.4100 0.9692
    - 0.4125 0.9266
    - 0.4150 0.8788
    - 0.4175 1.0487
    - 0.4200 0.9945
    - 0.4225 1.0679
    - 0.4250 1.1504
    - 0.4275 1.0910
    - 0.4300 1.0896
    - 0.4325 1.2492
    - 0.4350 1.1878
    - 0.4375 1.4075
    - 0.4400 1.3605
    - 0.4425 1.2908
    - 0.4450 1.4750
    - 0.4475 1.4977
    - 0.4500 1.4203
    - 0.4525 1.6315
    - 0.4550 1.6213
    - 0.4575 1.6144
    - 0.4600 1.8051
    - 0.4625 1.7182
    - 0.4650 1.6395
    - 0.4675 1.8598
    - 0.4700 1.8145
    - 0.4725 1.9706
    - 0.4750 2.0057
    - 0.4775 1.9020
    - 0.4800 1.9345
    - 0.4825 2.0532
    - 0.4850 1.9478
    - 0.4875 1.8735
    - 0.4900 2.0614
    - 0.4925 1.9558
    - 0.4950 2.1030
    - 0.4975 2.0616
    - 0.5000 1.9549
    - 0.5025 1.9940
    - 0.5050 2.0352
    - 0.5075 1.9323
    - 0.5100 2.0692
    - 0.5125 1.9630
    - 0.5150 1.8619
    - 0.5175 1.9440
    - 0.5200 1.8569
    - 0.5225 1.7608
    - 0.5250 1.7909
    - 0.5275 1.7553
    - 0.5300 1.6841
    - 0.5325 1.7272
    - 0.5350 1.6378
    - 0.5375 1.5533
    - 0.5400 1.5736
    - 0.5425 1.4934
    - 0.5450 1.4751
    - 0.5475 1.4171
    - 0.5500 1.3437
    - 0.5525 1.2903
    - 0.5550 1.2874
    - 0.5575 1.2208
    - 0.5600 1.1582
    - 0.5625 1.1612
    - 0.5650 1.1011
    - 0.5675 1.0885
    - 0.5700 1.0355
    - 0.5725 0.9819
    - 0.5750 0.9573
    - 0.5775 0.9383
    - 0.5800 0.8900
    - 0.5825 0.9292
    - 0.5850 0.8811
    - 0.5875 0.8361
    - 0.5900 0.8823
    - 0.5925 0.8376
    - 0.5950 0.7942
    - 0.5975 0.8467
    - 0.6000 0.8149
    - 0.6025 0.8588
    - 0.6050 0.8897
    - 0.6075 0.8436
    - 0.6100 0.8403
    - 0.6125 0.9445
    - 0.6150 0.8959
    - 0.6175 1.0577
    - 0.6200 1.0078
    - 0.6225 0.9564
    - 0.6250 1.1167
    - 0.6275 1.1016
    - 0.6300 1.0447
    - 0.6325 1.1657
    - 0.6350 1.2264
    - 0.6375 1.2679
    - 0.6400 1.4157
    - 0.6425 1.3437
    - 0.6450 1.3034
    - 0.6475 1.5163
    - 0.6500 1.4535
    - 0.6525 1.5114
    - 0.6550 1.6695
    - 0.6575 1.5833
    - 0.6600 1.7096
    - 0.6625 1.7909
    - 0.6650 1.6985
    - 0.6675 1.7114
    - 0.6700 1.8728
    - 0.6725 1.7969
    - 0.6750 2.0133
    - 0.6775 1.9420
    - 0.6800 1.8421
    - 0.6825 1.9998
    - 0.6850 2.0037
    - 0.6875 1.9000
    - 0.6900 2.1341
    - 0.6925 2.0242
    - 0.6950 1.9483
    - 0.6975 2.1024
    - 0.7000 1.9981
    - 0.7025 1.8955
    - 0.7050 2.0178
    - 0.7075 1.9536
    - 0.7100 1.9892
    - 0.7125 2.0030
    - 0.7150 1.8993
    - 0.7175 1.8244
    - 0.7200 1.9053
    - 0.7225 1.8070
    - 0.7250 1.7251
    - 0.7275 1.7720
    - 0.7300 1.6803
    - 0.7325 1.6818
    - 0.7350 1.6399
    - 0.7375 1.5550
    - 0.7400 1.4916
    - 0.7425 1.5128
    - 0.7450 1.4348
    - 0.7475 1.4421
    - 0.7500 1.3679
    - 0.7525 1.2971
    - 0.7550 1.2754
    - 0.7575 1.2180
    - 0.7600 1.1549
    - 0.7625 1.1587
    - 0.7650 1.0989
    - 0.7675 1.0433
    - 0.7700 1.0533
    - 0.7725 0.9989
    - 0.7750 0.9472
    - 0.7775 0.9515
    - 0.7800 0.9042
    - 0.7825 0.9025
    - 0.7850 0.8807
    - 0.7875 0.8351
    - 0.7900 0.8167
    - 0.7925 0.8580
    - 0.7950 0.8136
    - 0.7975 0.7900
    - 0.8000 0.8540
  LTspice 693 kHz only V:
    - 0.0000 0.0000
    - 0.0025 0.0069
    - 0.0050 0.2271
    - 0.0075 0.4918
    - 0.0100 0.7747
    - 0.0125 1.0468
    - 0.0150 1.3057
    - 0.0175 1.5530
    - 0.0200 1.7916
    - 0.0225 2.0236
    - 0.0250 2.2495
    - 0.0275 2.4684
    - 0.0300 2.6792
    - 0.0325 2.8825
    - 0.0350 3.0923
    - 0.0375 3.2539
    - 0.0400 3.4925
    - 0.0425 3.6505
    - 0.0450 3.8225
    - 0.0475 4.0472
    - 0.0500 4.1351
    - 0.0525 4.2466
    - 0.0550 4.0566
    - 0.0575 3.8841
    - 0.0600 3.7539
    - 0.0625 3.6009
    - 0.0650 3.4782
    - 0.0675 3.3664
    - 0.0700 3.2337
    - 0.0725 3.1337
    - 0.0750 3.0203
    - 0.0775 2.9146
    - 0.0800 2.8179
    - 0.0825 2.7108
    - 0.0850 2.6230
    - 0.0875 2.5401
    - 0.0900 2.4418
    - 0.0925 2.3634
    - 0.0950 2.2766
    - 0.0975 2.1976
    - 0.1000 2.1260
    - 0.1025 2.0444
    - 0.1050 1.9785
    - 0.1075 1.9125
    - 0.1100 1.8399
    - 0.1125 1.7797
    - 0.1150 1.7128
    - 0.1175 1.6540
    - 0.1200 1.6000
    - 0.1225 1.5378
    - 0.1250 1.4875
    - 0.1275 1.4365
    - 0.1300 1.3823
    - 0.1325 1.3367
    - 0.1350 1.2854
    - 0.1375 1.2415
    - 0.1400 1.2004
    - 0.1425 1.1533
    - 0.1450 1.1150
    - 0.1475 1.0757
    - 0.1500 1.0354
    - 0.1525 1.0008
    - 0.1550 0.9617
    - 0.1575 0.9289
    - 0.1600 0.8976
    - 0.1625 0.8621
    - 0.1650 0.8330
    - 0.1675 0.8028
    - 0.1700 0.7729
    - 0.1725 0.7468
    - 0.1750 0.7172
    - 0.1775 0.6926
    - 0.1800 0.6687
    - 0.1825 0.6421
    - 0.1850 0.6201
    - 0.1875 0.5970
    - 0.1900 0.5749
    - 0.1925 0.5551
    - 0.1950 0.5330
    - 0.1975 0.5145
    - 0.2000 0.4964
    - 0.2025 0.4765
    - 0.2050 0.4599
    - 0.2075 0.4423
    - 0.2100 0.4259
    - 0.2125 0.4111
    - 0.2150 0.3945
    - 0.2175 0.3807
    - 0.2200 0.3670
    - 0.2225 0.3523
    - 0.2250 0.3399
    - 0.2275 0.3264
    - 0.2300 0.3144
    - 0.2325 0.3032
    - 0.2350 0.2910
    - 0.2375 0.2806
    - 0.2400 0.2703
    - 0.2425 0.2595
    - 0.2450 0.2503
    - 0.2475 0.2401
    - 0.2500 0.2313
    - 0.2525 0.2230
    - 0.2550 0.2138
    - 0.2575 0.2061
    - 0.2600 0.1984
    - 0.2625 0.1906
    - 0.2650 0.1837
    - 0.2675 0.1762
    - 0.2700 0.1697
    - 0.2725 0.1636
    - 0.2750 0.1568
    - 0.2775 0.1511
    - 0.2800 0.1453
    - 0.2825 0.1396
    - 0.2850 0.1346
    - 0.2875 0.1290
    - 0.2900 0.1243
    - 0.2925 0.1198
    - 0.2950 0.1148
    - 0.2975 0.1106
    - 0.3000 0.1063
    - 0.3025 0.1022
    - 0.3050 0.0985
    - 0.3075 0.0945
    - 0.3100 0.0910
    - 0.3125 0.0877
    - 0.3150 0.0841
    - 0.3175 0.0810
    - 0.3200 0.0779
    - 0.3225 0.0749
    - 0.3250 0.0722
    - 0.3275 0.0692
    - 0.3300 0.0667
    - 0.3325 0.0643
    - 0.3350 0.0617
    - 0.3375 0.0595
    - 0.3400 0.0572
    - 0.3425 0.0550
    - 0.3450 0.0531
    - 0.3475 0.0509
    - 0.3500 0.0491
    - 0.3525 0.0474
    - 0.3550 0.0455
    - 0.3575 0.0439
    - 0.3600 0.0422
    - 0.3625 0.0407
    - 0.3650 0.0393
    - 0.3675 0.0377
    - 0.3700 0.0364
    - 0.3725 0.0351
    - 0.3750 0.0338
    - 0.3775 0.0326
    - 0.3800 0.0314
    - 0.3825 0.0303
    - 0.3850 0.0293
    - 0.3875 0.0281
    - 0.3900 0.0272
    - 0.3925 0.0263
    - 0.3950 0.0253
    - 0.3975 0.0245
    - 0.4000 0.0236
    - 0.4025 0.0228
    - 0.4050 0.0221
    - 0.4075 0.0212
    - 0.4100 0.0206
    - 0.4125 0.0199
    - 0.4150 0.0192
    - 0.4175 0.0186
    - 0.4200 0.0180
    - 0.4225 0.0174
    - 0.4250 0.0169
    - 0.4275 0.0163
    - 0.4300 0.0158
    - 0.4325 0.0153
    - 0.4350 0.0148
    - 0.4375 0.0144
    - 0.4400 0.0139
    - 0.4425 0.0135
    - 0.4450 0.0132
    - 0.4475 0.0127
    - 0.4500 0.0124
    - 0.4525 0.0120
    - 0.4550 0.0116
    - 0.4575 0.0114
    - 0.4600 0.0110
    - 0.4625 0.0107
    - 0.4650 0.0104
    - 0.4675 0.0101
    - 0.4700 0.0099
    - 0.4725 0.0096
    - 0.4750 0.0093
    - 0.4775 0.0091
    - 0.4800 0.0088
    - 0.4825 0.0087
    - 0.4850 0.0085
    - 0.4875 0.0082
    - 0.4900 0.0081
    - 0.4925 0.0078
    - 0.4950 0.0077
    - 0.4975 0.0075
    - 0.5000 0.0073
    - 0.5025 0.0072
    - 0.5050 0.0070
    - 0.5075 0.0068
    - 0.5100 0.0067
    - 0.5125 0.0066
    - 0.5150 0.0064
    - 0.5175 0.0063
    - 0.5200 0.0062
    - 0.5225 0.0061
    - 0.5250 0.0060
    - 0.5275 0.0058
    - 0.5300 0.0058
    - 0.5325 0.0056
    - 0.5350 0.0055
    - 0.5375 0.0055
    - 0.5400 0.0053
    - 0.5425 0.0053
    - 0.5450 0.0052
    - 0.5475 0.0051
    - 0.5500 0.0050
    - 0.5525 0.0049
    - 0.5550 0.0049
    - 0.5575 0.0048
    - 0.5600 0.0047
    - 0.5625 0.0047
    - 0.5650 0.0046
    - 0.5675 0.0045
    - 0.5700 0.0045
    - 0.5725 0.0044
    - 0.5750 0.0044
    - 0.5775 0.0043
    - 0.5800 0.0042
    - 0.5825 0.0042
    - 0.5850 0.0042
    - 0.5875 0.0041
    - 0.5900 0.0041
    - 0.5925 0.0040
    - 0.5950 0.0040
    - 0.5975 0.0040
    - 0.6000 0.0039
    - 0.6025 0.0039
    - 0.6050 0.0038
    - 0.6075 0.0038
    - 0.6100 0.0038
    - 0.6125 0.0037
    - 0.6150 0.0037
    - 0.6175 0.0037
    - 0.6200 0.0036
    - 0.6225 0.0036
    - 0.6250 0.0036
    - 0.6275 0.0036
    - 0.6300 0.0036
    - 0.6325 0.0035
    - 0.6350 0.0035
    - 0.6375 0.0035
    - 0.6400 0.0034
    - 0.6425 0.0034
    - 0.6450 0.0034
    - 0.6475 0.0034
    - 0.6500 0.0034
    - 0.6525 0.0033
    - 0.6550 0.0033
    - 0.6575 0.0033
    - 0.6600 0.0033
    - 0.6625 0.0033
    - 0.6650 0.0032
    - 0.6675 0.0032
    - 0.6700 0.0033
    - 0.6725 0.0032
    - 0.6750 0.0032
    - 0.6775 0.0032
    - 0.6800 0.0032
    - 0.6825 0.0032
    - 0.6850 0.0031
    - 0.6875 0.0031
    - 0.6900 0.0031
    - 0.6925 0.0031
    - 0.6950 0.0031
    - 0.6975 0.0031
    - 0.7000 0.0031
    - 0.7025 0.0031
    - 0.7050 0.0030
    - 0.7075 0.0031
    - 0.7100 0.0031
    - 0.7125 0.0030
    - 0.7150 0.0030
    - 0.7175 0.0030
    - 0.7200 0.0030
    - 0.7225 0.0030
    - 0.7250 0.0030
    - 0.7275 0.0030
    - 0.7300 0.0030
    - 0.7325 0.0030
    - 0.7350 0.0030
    - 0.7375 0.0029
    - 0.7400 0.0029
    - 0.7425 0.0030
    - 0.7450 0.0029
    - 0.7475 0.0029
    - 0.7500 0.0029
    - 0.7525 0.0029
    - 0.7550 0.0029
    - 0.7575 0.0029
    - 0.7600 0.0029
    - 0.7625 0.0029
    - 0.7650 0.0029
    - 0.7675 0.0029
    - 0.7700 0.0029
    - 0.7725 0.0029
    - 0.7750 0.0029
    - 0.7775 0.0029
    - 0.7800 0.0029
    - 0.7825 0.0029
    - 0.7850 0.0028
    - 0.7875 0.0029
    - 0.7900 0.0029
    - 0.7925 0.0028
    - 0.7950 0.0029
    - 0.7975 0.0028
    - 0.8000 0.0028
data: 02-wdf-superhet.en.csv computed
colors:
  NHK Radio 1 594 kHz mV: yellow
  LTspice V: blue
  LTspice 693 kHz only V: blue
  WDF V: red
  WDF 693 kHz only V: green
notes:
  - mark 0.49
  - mark 0.59
  - text below: ○ is WDF every 5 µs. Green is with only the 693 kHz station (NHK Radio 2)
```

![Graph](out/graph/02-wdf-vs-spice-results.en-12.svg)

| Time | LTspice | WDF |
| --- | --- | --- |
| 0.1 ms | 3.8911 V | 3.8746 V |
| 0.2 ms | 1.5232 V | 1.5342 V |
| 0.4 ms | 0.8543 V | 0.8805 V |
| 0.6 ms | 0.8149 V | 0.8222 V |
| 0.8 ms | 0.8540 V | 0.8553 V |

- The peak right after power-on (0.05 to 0.2 ms) is the motion until the detector's C9 and the IF tuned circuits settle.
  From 0.3 ms on, out goes up and down with the 5 kHz tone (period 0.2 ms). The peak from 0.4 to 0.8 ms is LTspice 2.146 V and WDF 2.145 V,
  and the trough is LTspice 0.776 V and WDF 0.789 V.
- With only the neighboring 693 kHz NHK Radio 2 (Tokyo) applied, out is within 1 mV of the case with no station (green in Fig. 21).
  693 kHz becomes 356 kHz at the IF and falls outside the IF tuning.
- At 64 ticks, the difference from the reference computation solved with the same trapezoidal rule is 2.4 mV. 56 mV at 32 ticks, 0.4 mV at 128 ticks.
- The difference from LTspice is at most 74 mV (0.30 ms). That is about 3.5% of the peak, a larger proportion than in the circuits so far.
  The difference between the reference computation and LTspice is also 74 mV, and comes from the coarseness of the 20 MHz step. With the reference computation's step at 40 MHz the difference is 17 mV,
  and it drops to 3.5 mV at 80 MHz and 0.75 mV at 160 MHz.

Fig. 22 zooms into 20 µs of the IF wave.

```graph
# Graph (tommie-fence graph fence)
title: Fig. 22 AM radio IF (c2 = collector of Q2, 20 µs zoomed in)
lang: en
x: Time ms 0.5..0.52
y:
  - Antenna mV -2..2
  - Voltage V 4..14
lines:
  NHK Radio 1 594 kHz mV: (1+0.5*sin(2*pi*5*x))*sin(2*pi*594*x)
  Vcc V: 9
  LTspice V:
    - 0.50000 5.3254
    - 0.50005 5.7244
    - 0.50010 6.1766
    - 0.50015 6.6713
    - 0.50020 7.1974
    - 0.50025 7.7441
    - 0.50030 8.3008
    - 0.50035 8.8573
    - 0.50040 9.4040
    - 0.50045 9.9331
    - 0.50050 10.4392
    - 0.50055 10.9211
    - 0.50060 11.3807
    - 0.50065 11.8190
    - 0.50070 12.2308
    - 0.50075 12.6037
    - 0.50080 12.9220
    - 0.50085 13.1673
    - 0.50090 13.3070
    - 0.50095 13.3552
    - 0.50100 13.3165
    - 0.50105 13.1819
    - 0.50110 12.9470
    - 0.50115 12.6145
    - 0.50120 12.1913
    - 0.50125 11.6862
    - 0.50130 11.1108
    - 0.50135 10.4786
    - 0.50140 9.8056
    - 0.50145 9.1109
    - 0.50150 8.4174
    - 0.50155 7.7511
    - 0.50160 7.1366
    - 0.50165 6.5910
    - 0.50170 6.1226
    - 0.50175 5.7332
    - 0.50180 5.4211
    - 0.50185 5.1840
    - 0.50190 5.0196
    - 0.50195 4.9264
    - 0.50200 4.9029
    - 0.50205 4.9479
    - 0.50210 5.0594
    - 0.50215 5.2351
    - 0.50220 5.4716
    - 0.50225 5.7653
    - 0.50230 6.1119
    - 0.50235 6.5072
    - 0.50240 6.9483
    - 0.50245 7.4346
    - 0.50250 7.9676
    - 0.50255 8.5474
    - 0.50260 9.1670
    - 0.50265 9.8109
    - 0.50270 10.4584
    - 0.50275 11.0866
    - 0.50280 11.6740
    - 0.50285 12.2013
    - 0.50290 12.6528
    - 0.50295 13.0159
    - 0.50300 13.2775
    - 0.50305 13.4115
    - 0.50310 13.4470
    - 0.50315 13.3886
    - 0.50320 13.2306
    - 0.50325 12.9731
    - 0.50330 12.6238
    - 0.50335 12.1948
    - 0.50340 11.7031
    - 0.50345 11.1705
    - 0.50350 10.6192
    - 0.50355 10.0661
    - 0.50360 9.5200
    - 0.50365 8.9847
    - 0.50370 8.4616
    - 0.50375 7.9522
    - 0.50380 7.4597
    - 0.50385 6.9887
    - 0.50390 6.5456
    - 0.50395 6.1372
    - 0.50400 5.7709
    - 0.50405 5.4539
    - 0.50410 5.1928
    - 0.50415 4.9941
    - 0.50420 4.8634
    - 0.50425 4.8061
    - 0.50430 4.8280
    - 0.50435 4.9366
    - 0.50440 5.1408
    - 0.50445 5.4480
    - 0.50450 5.8577
    - 0.50455 6.3600
    - 0.50460 6.9376
    - 0.50465 7.5693
    - 0.50470 8.2333
    - 0.50475 8.9086
    - 0.50480 9.5761
    - 0.50485 10.2186
    - 0.50490 10.8212
    - 0.50495 11.3703
    - 0.50500 11.8545
    - 0.50505 12.2642
    - 0.50510 12.5920
    - 0.50515 12.8329
    - 0.50520 12.9846
    - 0.50525 13.0488
    - 0.50530 13.0320
    - 0.50535 12.9458
    - 0.50540 12.8038
    - 0.50545 12.6151
    - 0.50550 12.3821
    - 0.50555 12.1023
    - 0.50560 11.7720
    - 0.50565 11.3888
    - 0.50570 10.9528
    - 0.50575 10.4674
    - 0.50580 9.9389
    - 0.50585 9.3758
    - 0.50590 8.7885
    - 0.50595 8.1886
    - 0.50600 7.5886
    - 0.50605 7.0015
    - 0.50610 6.4409
    - 0.50615 5.9209
    - 0.50620 5.4564
    - 0.50625 5.0643
    - 0.50630 4.7634
    - 0.50635 4.5718
    - 0.50640 4.5004
    - 0.50645 4.5502
    - 0.50650 4.7136
    - 0.50655 4.9780
    - 0.50660 5.3291
    - 0.50665 5.7518
    - 0.50670 6.2321
    - 0.50675 6.7563
    - 0.50680 7.3115
    - 0.50685 7.8853
    - 0.50690 8.4655
    - 0.50695 9.0404
    - 0.50700 9.5993
    - 0.50705 10.1322
    - 0.50710 10.6307
    - 0.50715 11.0890
    - 0.50720 11.5051
    - 0.50725 11.8813
    - 0.50730 12.2218
    - 0.50735 12.5269
    - 0.50740 12.7897
    - 0.50745 12.9982
    - 0.50750 13.1380
    - 0.50755 13.1941
    - 0.50760 13.1619
    - 0.50765 13.0389
    - 0.50770 12.8212
    - 0.50775 12.5103
    - 0.50780 12.1111
    - 0.50785 11.6315
    - 0.50790 11.0812
    - 0.50795 10.4725
    - 0.50800 9.8192
    - 0.50805 9.1371
    - 0.50810 8.4441
    - 0.50815 7.7616
    - 0.50820 7.1139
    - 0.50825 6.5264
    - 0.50830 6.0192
    - 0.50835 5.6030
    - 0.50840 5.2804
    - 0.50845 5.0488
    - 0.50850 4.9036
    - 0.50855 4.8399
    - 0.50860 4.8530
    - 0.50865 4.9388
    - 0.50870 5.0929
    - 0.50875 5.3110
    - 0.50880 5.5880
    - 0.50885 5.9185
    - 0.50890 6.2964
    - 0.50895 6.7153
    - 0.50900 7.1691
    - 0.50905 7.6525
    - 0.50910 8.1623
    - 0.50915 8.6985
    - 0.50920 9.2620
    - 0.50925 9.8495
    - 0.50930 10.4496
    - 0.50935 11.0440
    - 0.50940 11.6115
    - 0.50945 12.1314
    - 0.50950 12.5848
    - 0.50955 12.9564
    - 0.50960 13.2219
    - 0.50965 13.3613
    - 0.50970 13.4110
    - 0.50975 13.3684
    - 0.50980 13.2266
    - 0.50985 12.9834
    - 0.50990 12.6443
    - 0.50995 12.2185
    - 0.51000 11.7186
    - 0.51005 11.1614
    - 0.51010 10.5686
    - 0.51015 9.9645
    - 0.51020 9.3703
    - 0.51025 8.7993
    - 0.51030 8.2578
    - 0.51035 7.7478
    - 0.51040 7.2703
    - 0.51045 6.8268
    - 0.51050 6.4202
    - 0.51055 6.0544
    - 0.51060 5.7345
    - 0.51065 5.4653
    - 0.51070 5.2518
    - 0.51075 5.0984
    - 0.51080 5.0087
    - 0.51085 4.9861
    - 0.51090 5.0330
    - 0.51095 5.1521
    - 0.51100 5.3472
    - 0.51105 5.6243
    - 0.51110 5.9895
    - 0.51115 6.4445
    - 0.51120 6.9818
    - 0.51125 7.5852
    - 0.51130 8.2338
    - 0.51135 8.9049
    - 0.51140 9.5766
    - 0.51145 10.2289
    - 0.51150 10.8442
    - 0.51155 11.4072
    - 0.51160 11.9051
    - 0.51165 12.3270
    - 0.51170 12.6645
    - 0.51175 12.9112
    - 0.51180 13.0634
    - 0.51185 13.1200
    - 0.51190 13.0838
    - 0.51195 12.9618
    - 0.51200 12.7662
    - 0.51205 12.5133
    - 0.51210 12.2177
    - 0.51215 11.8874
    - 0.51220 11.5245
    - 0.51225 11.1274
    - 0.51230 10.6948
    - 0.51235 10.2271
    - 0.51240 9.7272
    - 0.51245 9.2010
    - 0.51250 8.6563
    - 0.51255 8.1027
    - 0.51260 7.5508
    - 0.51265 7.0118
    - 0.51270 6.4972
    - 0.51275 6.0188
    - 0.51280 5.5883
    - 0.51285 5.2179
    - 0.51290 4.9211
    - 0.51295 4.7131
    - 0.51300 4.6103
    - 0.51305 4.6246
    - 0.51310 4.7587
    - 0.51315 5.0055
    - 0.51320 5.3517
    - 0.51325 5.7807
    - 0.51330 6.2754
    - 0.51335 6.8191
    - 0.51340 7.3960
    - 0.51345 7.9916
    - 0.51350 8.5922
    - 0.51355 9.1846
    - 0.51360 9.7568
    - 0.51365 10.2977
    - 0.51370 10.7973
    - 0.51375 11.2475
    - 0.51380 11.6426
    - 0.51385 11.9802
    - 0.51390 12.2627
    - 0.51395 12.4965
    - 0.51400 12.6868
    - 0.51405 12.8329
    - 0.51410 12.9275
    - 0.51415 12.9601
    - 0.51420 12.9207
    - 0.51425 12.8015
    - 0.51430 12.5981
    - 0.51435 12.3099
    - 0.51440 11.9400
    - 0.51445 11.4940
    - 0.51450 10.9804
    - 0.51455 10.4096
    - 0.51460 9.7936
    - 0.51465 9.1462
    - 0.51470 8.4826
    - 0.51475 7.8195
    - 0.51480 7.1760
    - 0.51485 6.5740
    - 0.51490 6.0379
    - 0.51495 5.5891
    - 0.51500 5.2409
    - 0.51505 4.9968
    - 0.51510 4.8539
    - 0.51515 4.8056
    - 0.51520 4.8441
    - 0.51525 4.9618
    - 0.51530 5.1514
    - 0.51535 5.4060
    - 0.51540 5.7185
    - 0.51545 6.0817
    - 0.51550 6.4881
    - 0.51555 6.9298
    - 0.51560 7.3988
    - 0.51565 7.8875
    - 0.51570 8.3888
    - 0.51575 8.8980
    - 0.51580 9.4133
    - 0.51585 9.9360
    - 0.51590 10.4661
    - 0.51595 10.9968
    - 0.51600 11.5141
    - 0.51605 11.9992
    - 0.51610 12.4330
    - 0.51615 12.7975
    - 0.51620 13.0751
    - 0.51625 13.2312
    - 0.51630 13.2936
    - 0.51635 13.2673
    - 0.51640 13.1451
    - 0.51645 12.9229
    - 0.51650 12.6043
    - 0.51655 12.1967
    - 0.51660 11.7104
    - 0.51665 11.1584
    - 0.51670 10.5570
    - 0.51675 9.9271
    - 0.51680 9.2935
    - 0.51685 8.6801
    - 0.51690 8.1044
    - 0.51695 7.5756
    - 0.51700 7.0966
    - 0.51705 6.6678
    - 0.51710 6.2890
    - 0.51715 5.9607
    - 0.51720 5.6844
    - 0.51725 5.4626
    - 0.51730 5.2978
    - 0.51735 5.1923
    - 0.51740 5.1481
    - 0.51745 5.1664
    - 0.51750 5.2478
    - 0.51755 5.3922
    - 0.51760 5.5997
    - 0.51765 5.8708
    - 0.51770 6.2082
    - 0.51775 6.6164
    - 0.51780 7.0982
    - 0.51785 7.6491
    - 0.51790 8.2554
    - 0.51795 8.8975
    - 0.51800 9.5526
    - 0.51805 10.1985
    - 0.51810 10.8147
    - 0.51815 11.3836
    - 0.51820 11.8902
    - 0.51825 12.3222
    - 0.51830 12.6698
    - 0.51835 12.9257
    - 0.51840 13.0846
    - 0.51845 13.1428
    - 0.51850 13.1029
    - 0.51855 12.9703
    - 0.51860 12.7511
    - 0.51865 12.4576
    - 0.51870 12.1073
    - 0.51875 11.7189
    - 0.51880 11.3061
    - 0.51885 10.8756
    - 0.51890 10.4286
    - 0.51895 9.9648
    - 0.51900 9.4846
    - 0.51905 8.9904
    - 0.51910 8.4868
    - 0.51915 7.9807
    - 0.51920 7.4802
    - 0.51925 6.9945
    - 0.51930 6.5331
    - 0.51935 6.1057
    - 0.51940 5.7220
    - 0.51945 5.3913
    - 0.51950 5.1231
    - 0.51955 4.9274
    - 0.51960 4.8158
    - 0.51965 4.8016
    - 0.51970 4.8968
    - 0.51975 5.1057
    - 0.51980 5.4230
    - 0.51985 5.8351
    - 0.51990 6.3243
    - 0.51995 6.8716
    - 0.52000 7.4583
data: 02-wdf-superhet-if.csv computed
colors:
  NHK Radio 1 594 kHz mV: yellow
  Vcc V: magenta
  LTspice V: blue
  WDF 64 tick V: red
notes:
  - text below: ○ is the WDF value at every sample (50 ns).\nThe upper panel is the station wave reaching the antenna
```

![Graph](out/graph/02-wdf-vs-spice-results.en-13.svg)

- c2 swings about 9 Vpp at 455 kHz, centered on 9 V. The station, 1 mV at the antenna, becomes a few thousand times larger after 2 stages.
- At c2, the difference between WDF and LTspice is at most 0.56 V. This too is the coarseness of the step: WDF lies on the 20 MHz reference computation within 21 mV.
  With a 20 MHz step, the trapezoidal rule shifts the resonance of the tuned circuits down by about 0.17%, and in an IF with a 6 kHz bandwidth the phase shifts visibly.
  With the reference computation at 40 MHz the difference drops to 0.14 V, and to 0.03 V at 80 MHz.

### Omitted capacitances and transit time

Running LTspice with the full card (adding `Cje` = 25 pF, `Cjc` = 1 pF, `Tf` = 20 ns, `Tr` = 450 ns, `Rc` = 1 Ω),
out from 0.4 ms on becomes 0.06 to 0.28 V, about 1/8 of the case with the DC part only (0.78 to 2.15 V).
Adding them one at a time showed which one matters.

| Added | out (from 0.4 ms) | Swing of c2 |
| --- | --- | --- |
| None (DC part only) | 0.78 to 2.15 V | 9.0 Vpp |
| `Cje` | 0.77 to 2.12 V | 8.9 Vpp |
| `Cjc` | 0.51 to 1.88 V | 7.9 Vpp |
| `Tf` and `Tr` | 0.11 to 0.40 V | 2.4 Vpp |
| All | 0.06 to 0.28 V | 2.0 Vpp |

- `Tf` is the one that matters. Q2 has a collector current of 6.6 mA, so a diffusion capacitance of `Tf` × gm ≈ 20 ns × 0.25 S ≈ 5 nF appears at its base,
  which forms a divider with the 1 nF coupling capacitor C6 and weakens the IF.
- The WDF transistor has no capacitances yet, so this difference does not appear in WDF either. To get closer to the real thing,
  add `Tf` and the junction capacitance for each junction as capacitors (it becomes a part with state). At the amplifier's 1 kHz they have no effect.
- Running WDF in real time on the FPGA needs 20 MHz × 64 ticks = 1.28 G ticks/s. Each tick would have to finish in 0.8 ns,
  which is outside the current plan, built on the audio band (48 kHz × 32 ticks = 1.54 M ticks/s).

Verdict: correct as a computation, but not practical in the current plan (×).
WDF lies on the reference computation with the same trapezoidal rule within 2.4 mV, and the 74 mV difference from LTspice shrinks as the step is made finer: 17 mV (40 MHz), 3.5 mV (80 MHz).
On the other hand, real time needs 1.28 G ticks/s. Also, since the capacitances and transit time of the 2SC1815 were left out, the detector output is about 8 times that of the full card, which is closer to the real thing.
It can be used as an offline computation that checks the behavior of selecting a station, mixing and detecting.

## How to reproduce

```bash
.venv/bin/python -m pytest tests/test_ltspice.py
.venv/bin/python -m experiments.compare_ltspice
.venv/bin/python -m experiments.finer_steps     # "48 → 96 → 192 kHz" in the verdict table
```

The ○ in the graphs are `docs/02-wdf-*.csv` (the WDF value at every sample; every 100 samples for the medium-wave AM radio),
and the blue line is the LTspice CSV read at intervals of 1/2 to 1/4 of a 48 kHz sample (2.5 µs for the medium-wave AM radio).
For the medium-wave AM radio, the LTspice CSV was saved after reading the output out again at 50 ns intervals.
Only c2 in Fig. 22 is not kept in a CSV. It was read every 50 ns from the LTspice waveform file (.raw) and written into the note as the points of the line.
The station wave in Fig. 21 is the peak and trough values of the formula 1 mV × (1 + 0.5 sin 2π·5 kHz·t) × sin 2π·594 kHz·t.
The netlists used for the comparison of the omitted capacitances and transit time only add values to the `.model` line of [superhet.cir](../spice/superhet.cir), so they are not kept.
