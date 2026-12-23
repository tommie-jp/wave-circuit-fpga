# Receiving JJY (40 kHz) and sending the time over UART: a concept

English translation of [16-標準電波JJYを受けて時刻をUARTに出す構想.md](16-標準電波JJYを受けて時刻をUARTに出す構想.md). The Japanese note is the original.

Created: 2026-12-23

A concept note: receive JJY, the Japanese standard-time radio signal, at 40 kHz, compute the diode detector with this method, and send the decoded time to a PC over UART.
Nothing has been built. Nothing has been tried on the board, on the Pico or with an antenna; only the detector has been checked, in simulation.

## Conclusion

- **The detector should run in real time as it is built now.** At 250,000 samples a second a sample has 108 clocks, and a diode circuit needs 66 (arithmetic).
- **The pulse widths can be read.** One minute of signal with noise went through the Verilog of the detector, and the year, month, day, hour, minute and weekday were read back correctly (simulation).
- **A 9-bit ADC should be enough.** The simulation above used an input rounded to 9 bits.
- **The top speed of the Raspberry Pi Pico's ADC (500,000 samples a second) is not used.** A sample would have 54 clocks, and the 66 do not fit.
- **The antenna and the amplifier are the most uncertain part.** Arithmetic cannot settle them, so they come after the rest works with a wired signal.

## Overall shape

```mermaid
---
title: Fig. 1 From the antenna to the time output
---
flowchart TB
    ANT["Antenna<br>(tuned to 40 kHz)"] --> AMP["Amplifier"]
    AMP -->|analog| PICO["Raspberry Pi Pico<br>ADC, 250,000 samples a second"]
    PICO -->|"9 parallel bits and a strobe"| DET
    subgraph FPGA["FPGA (Tang Nano 20K)"]
        DET["Detector circuit<br>(computed with waves)"] --> PULSE["Threshold and pulse width"]
        PULSE --> CODE["Time code decoder"]
        CODE --> UART["UART transmitter"]
    end
    UART -->|USB serial| PC["The PC shows the time"]
```

Only the detector is computed with waves. Everything after it is ordinary digital logic.
Knowing the time does not need a simulated diode circuit ([note 09](09-strengths-and-weaknesses-vs-sdr.en.md)).
The aim is to show a computed diode detector receiving a real radio signal in real time.
The medium-wave radio is computed at 20 M samples a second and cannot reach real time; 40 kHz can.

## The JJY signal

The following was checked on NICT's pages (in Japanese: [time code](https://www.nict.go.jp/sts/jjy_signal.html), [how the signal is emitted](https://jjy.nict.go.jp/jjy/trans/index.html)).

- 40 kHz is sent from the Ohtakadoya-yama station (Fukushima).
- The amplitude is 100% at most and 10% at least. Once a second, the rising edge of a pulse marks the start of the second.
- The 55% point of the rising edge (the middle of 10% and 100%) matches the one-second signal of Japan Standard Time.
- How long the amplitude stays at 100% gives the symbol of that second (Table 1).

Table 1 Pulse widths and their meaning

| Time at 100% | Meaning |
| --- | --- |
| 0.8 s ± 5 ms | 0 |
| 0.5 s ± 5 ms | 1 |
| 0.2 s ± 5 ms | Marker (M, P0 to P5) |

Table 2 Layout of a minute (at minutes 15 and 45 it differs from second 40 on)

| Second | Content | Weights (one second each, in this order; `-` is always 0) |
| --- | --- | --- |
| 0 | Marker M | Start of the minute |
| 1–8 | Minute | 40, 20, 10, -, 8, 4, 2, 1 |
| 10–18 | Hour | -, -, 20, 10, -, 8, 4, 2, 1 |
| 20–28 | Day of the year (January 1 is 1), hundreds and tens | -, -, 200, 100, -, 80, 40, 20, 10 |
| 30–33 | Day of the year, ones | 8, 4, 2, 1 |
| 34–38 | Two fixed zeros, hour parity PA1, minute parity PA2, spare SU1 | Even parity |
| 40–48 | Spare SU2, last two digits of the year | SU2, 80, 40, 20, 10, 8, 4, 2, 1 |
| 50–58 | Weekday (Sunday is 0), leap second bits LS1 and LS2 | 4, 2, 1, LS1, LS2, -, -, -, - |
| 9, 19, 29, 39, 49, 59 | Markers P1 to P5, P0 | Two markers in a row (seconds 59 and 0) are the boundary of the minute |

Four things to watch when decoding:

- **The code gives the time at the start (M) of its own minute.** When the whole minute has been read, the next one has begun. Add one minute to the value and use it at the next M.
- **Minutes 15 and 45 carry no year and no weekday.** Seconds 40–48 hold the call sign in Morse code (with no second pulses), and seconds 50–55 announce service interruptions. Keep the year read before.
- **Only the hour and the minute have parity.** Parity does not catch a wrong day or year, so read two minutes in a row and check that the second is exactly one minute later before sending anything.
- **A minute with a leap second is one second longer or shorter.** It is not handled at first.

## Detector circuit

The shape is the diode detector that already passed on the board (Fig. 05 of [note 01](01-test-circuits.en.md), [note 12](12-checking-real-time-operation-over-jtag.en.md)). Only the values change.

Table 3 Values of the detector

| Part | Connection | Value |
| --- | --- | --- |
| Vs | Input (source resistance) | 50 Ω |
| D1 | In series from input to output | Default diode of the reference model |
| C1 | Output to ground | 10 nF |
| R1 | Output to ground | 100 kΩ |

The time constant of C1 and R1 is 1 ms: 40 times a period of 40 kHz (25 µs) and 1/200 of the shortest pulse (200 ms).

### Sample rate

Table 4 Sample rate and clocks available for a sample (27 MHz)

| Samples a second | Clocks a sample | Verdict |
| --- | --- | --- |
| 500,000 (limit of the Pico's ADC) | 54 | Not enough |
| 397,000 | 68 | The most that today's measuring setup ([hwtest/design.py](../hwtest/design.py)) accepts |
| **250,000** | **108** | The value of this concept, with 42 clocks to spare |

250,000 is exactly 27 MHz divided by 108, and the Pico can make it by dividing its 48 MHz ADC clock by exactly 192.
A period of 40 kHz is then 6.25 samples.

### Simulation results

The Verilog that [wavesim/verilog.py](../wavesim/verilog.py) writes for 250,000 samples a second and 32 ticks was run with Verilator.
The input is a 40 kHz carrier switched between 100% and 10% amplitude, with ±4 V rounded to 9 bits.

```graph
# Graph (tommie-fence graph fence)
title: Fig. 2 The detector output keeps the pulse widths (computed)
x: Time s 0..3
y: Voltage V 0..2
lines:
  Detector output V:
    - 0 0
    - 0.001 1.43
    - 0.2 1.43
    - 0.201 0.53
    - 0.202 0.19
    - 0.205 0.01
    - 0.21 0
    - 1 0
    - 1.001 1.43
    - 1.5 1.43
    - 1.501 0.53
    - 1.502 0.19
    - 1.505 0.01
    - 1.51 0
    - 2 0
    - 2.001 1.43
    - 2.8 1.43
    - 2.801 0.53
    - 2.802 0.19
    - 2.805 0.01
    - 2.81 0
    - 3 0
notes:
  - level 0.71V
  - text 0.1 1.65V: marker
  - text 1.25 1.65V: 1
  - text 2.4 1.65V: 0
```

![Graph](out/graph/16-receiving-jjy-time-over-uart.en.svg)

Fig. 2 is for an input amplitude of 2 V. The dashed line is the threshold, halfway between the high and the low output.

Table 5 Input amplitude and detector output (no noise; outputs are medians; the widths are for a marker, a 1 and a 0, in that order)

| Amplitude at 100% | Output (100%) | Output (10%) | Measured widths |
| --- | --- | --- | --- |
| 0.5 V | 0.087 V | 0.0005 V | 200.5, 500.5, 800.5 ms |
| 1 V | 0.489 V | 0.0005 V | 200.7, 500.7, 800.7 ms |
| 2 V | 1.411 V | 0.001 V | 200.7, 500.7, 800.7 ms |
| 3.9 V | 3.234 V | 0.031 V | 200.7, 500.7, 800.7 ms |

- The widths are 0.7 ms long because C1 takes that time to discharge halfway through R1 (1 ms × ln 2). That is small next to the 300 ms between symbols.
- The output at 10% is almost 0 because a diode carries hardly any current at a small voltage. The 100% and 10% levels end up further apart than at the input.
- Between 32 and 64 ticks the output (at 2 V) differed by 0.03 mV. 32 ticks are enough.
- The first 5000 outputs of the Verilog matched the integer model bit for bit.
- **A minute with noise was read too.** Noise centered on 40 kHz, 800 Hz wide and 0.4 V RMS was added to the 2 V signal (a signal-to-noise ratio of 11 dB).
  After a 21 ms average and the threshold, the widths were 795–802 ms for a 0, 494–500 ms for a 1 and 196–198 ms for a marker.
  All 60 symbols were the same as the original and read as Wednesday 2026-12-23 16:01.

Only one minute with one kind of noise was tried (run as four pieces of 15 seconds). How much noise makes the signal unreadable was not measured.
The scripts of this simulation are not in the repository.

## The Pico's ADC and the link to the FPGA

- **Start with 9 bits.** The ADC of the RP2040 has 12 bits, but its effective number of bits is given as 8.7 ([Pico SDK documentation](https://www.raspberrypi.com/documentation/pico-sdk/hardware.html)).
  Sending the upper 9 bits loses little.
- **Ten signal wires and ground.** Nine for data and one strobe that says the data is ready. Both boards use 3.3 V signals, so the plan is to connect them directly.
- **The strobe starts a sample in the FPGA.** The two boards have separate clocks, so the FPGA passes the strobe through two registers of its own clock and takes the data on the rising edge. Strobes are 4 µs (108 clocks) apart, so there is no hurry.
- **The voltage scale is only a shift.** With the ADC input at 1.65 V ± 1.65 V, subtracting 256 from the 9-bit value and shifting it left by 14 bits gives ±4 V in the circuit (1 V = 2^20).
  The 2 V of Table 5 is an amplitude of 0.83 V at the ADC pin. Down to 0.21 V (0.5 V in Table 5) the widths could still be read when there was no noise.

## Reading the time and sending it over UART

1. **Threshold.** Use the middle of the largest and smallest output of the last few seconds, so that it follows changes in signal strength.
2. **Width.** Average the output over about 20 ms and measure how long it stays above the threshold. Below 0.35 s is a marker, below 0.65 s is a 1, and anything longer is a 0.
3. **Sequence.** Two markers in a row start a minute. Collect 60 symbols, then check the positions of the markers, the parity and the range of the values.
4. **Clock.** After two good minutes in a row, set a clock inside the FPGA. It keeps running by itself when reception stops.
5. **Output.** Send one line a second such as `2026-12-23 16:01:00`. Until the clock is set, sending one character a second for the symbol just read (`M`, `0` or `1`) shows how reception is going.

The UART only transmits, because the USB serial of the board (BL616) drops characters when it sends and receives at the same time ([note 14](14-USBで音を通して回路を確かめる.md), in Japanese).
The transmitter in [rtl/serial_uart.v](../rtl/serial_uart.v) can be used. For an ordinary terminal program, lower today's 2 Mbps to 115,200 bps (`DIV2 = 469`, an error of 0.05%).

## Order of trials

Table 6 Order of trials. Each stage must pass before the next

| Stage | Input | What to check |
| --- | --- | --- |
| 1 | A JJY sequence made on the PC | The Verilog, including the time decoder, matches the Python model |
| 2 | A JJY wave made inside the FPGA | The board runs 250,000 samples a second and the time comes out of the UART. No external wiring |
| 3 | Samples sent by wire from the Pico (a wave made inside it) | No samples lost or corrupted on the parallel link |
| 4 | A 40 kHz signal connected by wire | The Pico's ADC and the voltage scale |
| 5 | Antenna and amplifier | The real signal. First record it with the Pico and look at its size and noise |

Playing a recording of JJY from the PC over USB has two limits.

- **A 48 kHz recording cannot hold a 40 kHz carrier.** It holds only up to 24 kHz. Record with the Pico at 250,000 samples a second, or test with a wave moved to a lower frequency.
- **It is not real time.** The round trip with the PC carries about 15,000 samples a second ([note 14](14-USBで音を通して回路を確かめる.md)), so a minute at 250,000 samples a second takes about 17 minutes.
  With a 12 kHz carrier and 48 kHz samples a minute takes about 3 minutes. At that rate too, the detector with the same values gave widths of 200.7, 500.7 and 800.7 ms (simulation).

## Antenna

- One example of tuning is a 15.8 mH coil with a 1000 pF capacitor. With a Q of 50 the bandwidth is about 800 Hz and the amplitude lags by only about 0.4 ms, which does not matter for the pulse widths (arithmetic).
- The signal is weak and hard to receive inside reinforced concrete buildings and underground. Place the antenna near a window facing the station, and several meters or more from devices that make noise ([NICT's FAQ](https://www.nict.go.jp/sts/jjy_faq.html), in Japanese).
- The gain of the amplifier cannot be chosen yet, because the output voltage of the antenna has not been measured. Choose it so that the amplitude at the ADC pin is about 0.8 V.

## Not checked yet

- That the board runs 250,000 samples a second. The detector of the same shape passed in real time at 48 kHz.
- That the Pico can send in parallel without gaps. The pins have not been chosen either.
- The signal strength and noise at the receiving place, the output of the antenna, and the gain needed.
- The time decoder. Its Verilog has not been written; the decoding above was done on the PC.

## Open questions

- Whether to put the tuned circuit inside the FPGA as well. Its values would need correcting: with the trapezoidal rule at 250,000 samples a second, an L and C chosen for 40 kHz resonate at 37.1 kHz (arithmetic).
- The amplifier circuit, and whether to change its gain automatically.
- For how many minutes a break in reception is acceptable once the clock is set.
