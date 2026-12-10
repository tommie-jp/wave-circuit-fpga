# Running only the stages after the IF on an FPGA

English translation of [08-IFから後ろだけをFPGAで回す案の検討.md](08-IFから後ろだけをFPGAで回す案の検討.md). The Japanese note is the original.

Written: 2026-12-11

A follow-up to Fig. 20 (medium-wave AM radio) in [02-wdf-vs-spice-results.en.md](02-wdf-vs-spice-results.en.md).
Running the whole radio in real time needs 1.28 G ticks/s (20 MHz × 64 ticks), and it was judged not feasible.
This note checks whether putting only part of it on the FPGA is within reach.

## Goal

- Build the antenna tuning, the Q1 mixer and the local oscillator from real parts.
- Capture the 455 kHz IF at the collector of Q1 with an ADC, and run the rest (the Q2 IF amplifier, the IF tuning and the detector) as a WDF on the Tang Nano 20K.
- If audio comes out in real time, the second half of the radio has been replaced by the FPGA.

```mermaid
---
title: Fig. 8-1 The first half built from real parts, the second half run as a WDF on the FPGA
---
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart LR
    subgraph REAL["Real parts"]
        direction TB
        ANT["Antenna tuning"] --> Q1["Q1 mixer<br>+ local oscillator"]
    end
    REAL -->|"455 kHz IF<br>(collector of Q1)"| ADC["ADC<br>(AD9226)"]
    ADC --> FP
    subgraph FP["WDF on the Tang Nano 20K"]
        direction TB
        Q2["Q2 IF amplifier"] --> TUNE["IF tuning<br>(L3, C7)"] --> DET["Detector (D1)"]
    end
    FP --> OUT["Audio"]
```

## Conclusion

- **Even the stages after the IF alone do not reach real time on the Tang Nano 20K.** The required rate drops to 320 M ticks/s (10 MHz × 32 ticks, 2% audio difference), but the Tang Nano 20K can probably deliver about 25 to 75 M ticks/s (estimate). It falls short by a factor of 4 to 13.
- The split itself is sound. A circuit of only the IF stage, fed with the waveform at the collector of Q1, matched the output of the whole radio within 21 mV.
- When the step is made coarser, correcting (prewarping) the C of the IF tuning makes the difference one order of magnitude smaller. Even with the correction, the step must be around 10 MHz as long as there is a 455 kHz tuned circuit.
- One sample needs 32 ticks. Changing the line resistance did not reduce it.
- To run it on the Tang Nano 20K, the ADC samples would be stored in SDRAM and then computed slower than real time. To keep real time, either use a different circuit with the IF lowered to about 50 kHz, or find a change to the method that reduces the ticks.
- **With the IF lowered to 50 kHz, the computation falls within the expected reach.** 1 MHz × 32 ticks = 32 M ticks/s gives a 3.7% audio difference, and 2 MHz × 24 ticks = 48 M ticks/s gives 0.8%.
  However, moving 594 kHz to 50 kHz in one step puts the image (694 kHz) on top of NHK Radio 2 (693 kHz). The antenna tuning attenuates it by only 12.8 dB, so a two-step conversion through 455 kHz is needed (see [Lowering the IF to 50 kHz](#lowering-the-if-to-50-khz)).

## The extracted circuit

Everything after C6 was taken as is from `SUPERHET` in [wavesim/netlist.py](../wavesim/netlist.py).
It has 15 parts (including 1 transistor and 1 diode) and 7 nets.

| Part | Connection | Role |
| --- | --- | --- |
| Vif (50 Ω) | input to GND | the waveform at the collector of Q1 captured by the ADC (AC component) |
| Vcc (1 Ω) | supply to GND | 0 V to 9 V over 50 µs |
| C6 1 nF, R5 47 kΩ, R6 10 kΩ | input to the base of Q2 | coupling and bias |
| Q2 2SC1815-GR, R7 100 Ω | | IF amplification |
| L3 100 µH, C7 1.22 nF, R8 22 kΩ | supply to the collector of Q2 | IF tuning (455 kHz, bandwidth about 6 kHz) |
| C8 1 nF, D1, R9 100 kΩ | collector to detector | coupling and detection |
| C9 470 pF, R10 100 kΩ | output to GND | detector output (audio) |

How the input is made:

- The whole radio is run through the reference computation (`simulate_mna`) with a 160 MHz step, and the waveform at the collector of Q1 (node 5) minus the supply voltage is taken.
- Its swing is 0.425 Vpp. It is decimated to each sample rate and given to Vif. This is the same form as capturing it with an ADC.

Compared at 160 MHz, the output of the IF stage alone (0.78 to 2.13 V) differs from the output of the whole radio by 20.7 mV.
The 50 Ω of Vif holds the input more firmly than the Q1 tuned circuit (22 kΩ) does, and that causes the shift.

## Step size

### Results

The same IF stage was solved with the reference computation at different steps and compared with the 160 MHz answer.
The comparison uses the audio from 0.4 to 0.6 ms (averaged over every 10 µs to remove the IF ripple). The audio swing is 1.35 V.

| Sample rate | No correction | C7 corrected |
| --- | --- | --- |
| 2.5 MHz | 1621.5 mV | 127.5 mV |
| 5 MHz | 1375.9 mV | 66.7 mV (4.9%) |
| 10 MHz | 203.2 mV | 30.3 mV (2.2%) |
| 20 MHz | 23.0 mV | 1.1 mV (0.08%) |
| 40 MHz | 10.1 mV | 1.1 mV |

```graph
# Graph (tommie-fence graph fence)
title: Fig. 8-2 Audio difference from a coarse step
lang: en
x: Sample rate Hz log 2M..50M
y: Error vs 160 MHz result mV log 0.5..5000
lines:
  No correction mV:
    - 2.5M 1621.5
    - 5M 1375.9
    - 10M 203.2
    - 20M 23.0
    - 40M 10.1
  C7 corrected mV:
    - 2.5M 127.5
    - 5M 66.7
    - 10M 30.3
    - 20M 1.1
    - 40M 1.1
notes:
  - text above: Correcting C7 makes it one order of magnitude smaller
  - mark 10M
```

![Graph](out/graph/08-only-the-stages-after-the-if-on-an-fpga.en-1.svg)

### How the correction (prewarp) works

The trapezoidal rule makes higher frequencies look lower. With a sample period `T`, a resonance `ω0` set by the circuit values
is computed as a resonance at `ωa = (2/T)·tan(ω0·T/2)`.
The IF tuning has a narrow bandwidth of about 6 kHz, so this shift changes the output a lot.

| Sample rate | Resonance shift without correction | Corrected C7 |
| --- | --- | --- |
| 5 MHz | −12.5 kHz | 1.1541 nF (−5.40%) |
| 10 MHz | −3.1 kHz | 1.2034 nF (−1.36%) |
| 20 MHz | −0.8 kHz | 1.2158 nF (−0.34%) |

The correction multiplies C7 by `(ω0/ωa)²` to bring the resonance back to 455 kHz.
It only changes a value in the netlist given to the FPGA. The computation itself does not change.

Even with the correction, a 4.9% difference remains at 5 MHz. Besides the resonance, the coupling capacitors and the fast action of the detector are also affected by the coarse step.

## Ticks needed per sample

The IF stage with C7 corrected was run as a WDF and compared with the reference computation at the same sample rate (detector output from 0.4 to 0.6 ms).
The line resistance is the default (the port resistance of the part × 0.5, and 500 Ω for the transistor and the diode).

| Sample rate | 8 ticks | 16 ticks | 32 ticks | 64 ticks |
| --- | --- | --- | --- | --- |
| 10 MHz | 2046.55 mV | 248.62 mV | 0.86 mV | 0.08 mV |
| 20 MHz | 2005.79 mV | 270.74 mV | 3.62 mV | 0.04 mV |

- With 32 ticks, the WDF's own difference is more than one order of magnitude smaller than the difference from the coarse step (30 mV at 10 MHz). 16 ticks are not enough.
- With the line resistance of the transistor and the diode set to 100 Ω, the ticks needed to settle from rest dropped from 38 to 22 at 10 MHz (`ticks_needed`, error 1e-4).
  But on the actual waveform the difference at 32 ticks was larger, 2.3 mV, and 35 mV remained even at 24 ticks.
  The line resistance cannot reduce the ticks. These two numbers were tried on the spot and are not in the script.

## Required tick rate

The required rate is "sample rate × 32 ticks".

| Sample rate | Required rate | Audio difference (C7 corrected) |
| --- | --- | --- |
| 5 MHz | 160 M ticks/s | 4.9% |
| 10 MHz | 320 M ticks/s | 2.2% |
| 20 MHz | 640 M ticks/s | 0.08% |
| (reference) whole radio 20 MHz × 64 ticks | 1.28 G ticks/s | 5.4% (difference from LTspice) |
| (reference) audio band 48 kHz × 32 ticks | 1.54 M ticks/s | — |

```graph
# Graph (tommie-fence graph fence)
title: Fig. 8-3 Required rate
lang: en
x: Sample rate Hz log 500k..50M
y: Required rate tick/s log 10M..2G
lines:
  At 32 ticks tick/s: 32*x
  IF 455 kHz tick/s:
    - 10M 320M: 10 MHz × 32
  IF 50 kHz, 32 ticks tick/s:
    - 1M 32M: 1 MHz × 32
  IF 50 kHz, 24 ticks tick/s:
    - 2M 48M: 2 MHz × 24
notes:
  - text above: A 455 kHz IF is out of reach, a 50 kHz IF is within reach
  - level 25M
  - level 75M
```

![Graph](out/graph/08-only-the-stages-after-the-if-on-an-fpga.en-2.svg)

The two level lines are the estimate of the rate the Tang Nano 20K can probably deliver (25 to 75 M ticks/s).

## Is the Tang Nano 20K enough

Specifications (checked in Sipeed's documentation): the FPGA is a GW2AR-LV18QN88C8/I7. It has 20,736 LUT4s,
48 18×18 multipliers, 828 Kbit of block SRAM, 64 Mbit of SDRAM (32 bits wide) and 2 PLLs.

What follows is an estimate and has not been checked on the FPGA.

- **Tick rate:** within one tick there are two stages of multiplication in a row, "part computation, then net computation", and the next tick cannot start until the previous one ends.
  Running at 100 to 150 MHz with 2 to 4 clocks per tick gives 25 to 75 M ticks/s.
  320 M ticks/s is the same as running at 320 MHz even with one tick per clock, which is hard even on FPGAs larger than Gowin's.
- **Multipliers:** laying out all parts and nets to run at the same time needs 3 each for the 13 two-pin parts and 1 each for the 29 lines, 60 to 70 in total. 48 is not enough, and sharing them makes the tick even slower.
- **Transistor and diode:** they need an exponential function and Newton's method. The integer model ([wavesim/fixed_sim.py](../wavesim/fixed_sim.py)) handles only linear parts so far.

## ADC

At the collector of Q1, a 0.425 Vpp IF rides on 9 V. A capacitor blocks the DC, and the signal is amplified about 4 times before the ADC.

- **AD9226** (Analog Devices): 12 bits, up to 65 MS/s, parallel output. The analog side runs at 5 V, and the output supply DRVDD can be 3.3 V.
  Modules carrying it are cheap from online shops. Some sources say the output format differs between modules, so check it on the board before connecting.
- Use a PLL to make 10 MHz or 20 MHz from the 27 MHz oscillator of the Tang Nano 20K, and use it both as the ADC clock and as one sample of the WDF.
- It takes 13 pins: 12 data and 1 clock.

## Lowering the IF to 50 kHz

The lower the IF, the coarser the step can be, and the lower the required tick rate. Whether a 50 kHz IF is practical was checked both as a radio and as a computation.

### A single conversion does not work (the image lands on NHK Radio 2)

Moving 594 kHz to 50 kHz in one step puts the local oscillator at 644 kHz and the image at 594 + 2 × 50 = 694 kHz.
In Tokyo, NHK Radio 2 (693 kHz) is sent from the same transmitter as NHK Radio 1, so it enters as the image.

The antenna tuning of `SUPERHET` (Q1 removed, up to the base) was solved with the reference computation, and the levels reaching the base of Q1 were compared.

| Frequency | Ratio to 594 kHz | What it is |
| --- | --- | --- |
| 594 kHz | 0 dB | the wanted station (NHK Radio 1) |
| 603 kHz | −1.1 dB | the neighbor 9 kHz above |
| 693 kHz | −12.8 dB | NHK Radio 2. Almost the same as the image (694 kHz) with a 50 kHz IF |
| 1504 kHz | −28.7 dB | the image with a 455 kHz IF |

- With a single conversion to 50 kHz, NHK Radio 2 mixes in at about 1/4 the level of Radio 1. The 1 kHz difference between 693 kHz and 694 kHz enters the IF band as a beat tone.
- So use a two-step conversion through 455 kHz. After the 455 kHz IF, add a second mixer and a 405 kHz (or 505 kHz) oscillator to move it to 50 kHz.
  The second image (355 kHz or 555 kHz) is attenuated by about 60 dB by two 455 kHz tuned stages (bandwidth about 6 kHz). This is an estimate from the single-tuned formula and has not been checked by computation.
- The second mixer could also be done as a multiplication inside the FPGA. Capture the 455 kHz IF at 2 MS/s and multiply by a 405 kHz sine wave.
  But then that mixer is not a WDF part; it is preprocessing after the ADC.

### The second IF stage

Same form as the Q2 stage of `SUPERHET`, with only the values changed for 50 kHz.

| Part | 455 kHz IF (original circuit) | 50 kHz IF | Reason for the change |
| --- | --- | --- | --- |
| L3, C7 | 100 µH, 1.22 nF | 10 mH, 1 nF (50.33 kHz) | resonance at 50 kHz |
| R8 | 22 kΩ (bandwidth about 6 kHz) | 18 kΩ (Q about 5.7, bandwidth about 9 kHz) | pass the audio band |
| C6, C8 (coupling) | 1 nF | 1 nF unchanged | see "Observations" below |
| After the detector | none | added a low-pass of R11 22 kΩ, C10 1.5 nF | remove the IF ripple |

The input is a 50.33 kHz, 0.03 V carrier modulated 50% by a 5 kHz tone. The collector of Q2 swings about 9 Vpp, matching the original circuit (8.9 Vpp).

The ratio of IF to audio is only 10, so the detector alone leaves IF ripple.

| Where | 5 kHz tone | 50 kHz ripple |
| --- | --- | --- |
| Detector output | 0.624 V | 0.150 V (24% of the tone) |
| After the low-pass | 0.203 V | 0.013 V (6.5% of the tone) |

The low-pass also lowers the 5 kHz tone to 1/3, so one more audio amplifier stage is needed.

### Step and number of ticks

Compared with the answer at a 16 MHz step (4 to 6 ms, averaged over every 20 µs). The audio swing is 0.405 Vpp.

| Sample rate | Difference from the coarse step |
| --- | --- |
| 0.5 MHz | 73.7 mV (18.2%) |
| 1 MHz | 15.1 mV (3.7%) |
| 2 MHz | 3.2 mV (0.8%) |
| 4 MHz | 1.0 mV (0.2%) |

Difference between the WDF and the reference computation at the same sample rate (default line resistance):

| Sample rate | 16 ticks | 24 ticks | 32 ticks | 48 ticks |
| --- | --- | --- | --- | --- |
| 1 MHz | 83.61 mV | 7.45 mV | 0.68 mV | 0.05 mV |
| 2 MHz | 18.79 mV | 0.41 mV | 0.08 mV | 0.01 mV |

| Combination | Required rate | Audio difference |
| --- | --- | --- |
| 1 MHz × 32 ticks | 32 M ticks/s | 3.7% |
| 2 MHz × 24 ticks | 48 M ticks/s | 0.8% |

- Both fall within the Tang Nano 20K estimate (25 to 75 M ticks/s). But if sharing multipliers slows the tick down, they do not reach it.
- There are 17 parts + 1 transistor, about the same size as the 455 kHz IF stage. The problem that 48 multipliers are not enough is unchanged.
- The ADC only needs 1 to 2 MS/s. An ADC slower than the AD9226 is enough.

### Observations

- **The correction (prewarp) has no effect.** The bandwidth is wide (Q about 5.7), so the resonance shift does not matter, and the difference comes from the coupling capacitors and the fast action of the detector.
- **Driving Q2 into clipping makes the difference from the coarse step larger.** With the input at 0.14 V and the collector swinging from 0.4 to 18 V, the difference at 1 MHz exceeded 1 V. Sharp nonlinear action cannot be followed without a finer step.
- **Larger coupling capacitors increase the ticks.** With C6 and C8 at 10 nF, the ticks to settle (error 1e-4) increased from 20 to 76 at 1 MHz.
  At 1 MHz, the port resistance of 10 nF is 50 Ω and that of L3 is 20 kΩ, so the line resistances that meet differ widely. When choosing values, the number of ticks must be checked too.
  These two were tried along the way and are not in the script.

## Possible paths

| Path | On the Tang Nano 20K | What is given up |
| --- | --- | --- |
| Store the ADC samples in SDRAM, compute slowly and play back later | Expected to fit. 10 MS/s at 16 bits stores about 0.4 s | No longer real time |
| Make the second IF 50 kHz and run the stages after it | 32 to 48 M ticks/s, within the estimate (25 to 75 M ticks/s). The next step is to check it on the FPGA | No longer this radio. A second mixer and oscillator are needed |
| Run only the stages after the detector | 48 kHz × 32 ticks = 1.54 M ticks/s, easily within reach | Only the audio part runs on the FPGA |
| Change the method to reduce ticks (for example, solve the IF tuned circuit as one block at once) | Not studied | Breaks the shape of the method, where each part sees only its own lines |

An ordinary SDR converts the captured wave in frequency by digital multiplication and processes it after moving it to a low frequency.
Its purpose differs from this method, which runs the parts of a circuit as they are, so it was not used as a point of comparison.

## How to reproduce

```bash
.venv/bin/python -m experiments.if_stage   # about 2 min 20 s
.venv/bin/python -m experiments.if_50khz   # about 2 min 30 s
```

- [experiments/if_stage.py](../experiments/if_stage.py) — the 455 kHz IF stage. Prints the split check, the step table and the tick table, in that order.
- [experiments/if_50khz.py](../experiments/if_50khz.py) — the plan to lower the IF to 50 kHz. Prints the antenna tuning, the ripple, the step table and the tick table, in that order.

## References

- [Tang Nano 20K (Sipeed Wiki)](https://wiki.sipeed.com/hardware/en/tang/tang-nano-20k/nano-20k.html) — FPGA part number, numbers of LUT4s, multipliers and SDRAM
- [$25 Sipeed Tang Nano 20K FPGA board (CNX Software)](https://www.cnx-software.com/2023/05/22/25-sipeed-tang-nano-20k-fpga-board-can-simulate-a-risc-v-core-run-linux-retro-games/) — confirms 48 multipliers and 64 Mbit SDRAM
- [AD9226 (Analog Devices)](https://www.analog.com/en/products/ad9226.html) — 12 bits, 65 MS/s, supply voltages
