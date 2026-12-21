"""Input signals used by the experiments and tests (sample index -> volts)."""

from __future__ import annotations

import math
from collections.abc import Callable

from .netlist import DEFAULT_SAMPLE_RATE_HZ, SUPERHET_SAMPLE_RATE_HZ

_STEP_DELAY_SAMPLES = 100


def unit_step(n: int) -> float:
    """0 V at sample 0, 1 V afterwards (a ramp lasting one sample; LTspice gets the same ramp)."""
    return 0.0 if n == 0 else 1.0


def sine_plus_step(n: int) -> float:
    """1 kHz, 1 V sine with a 1 V step added after sample 100."""
    sine = math.sin(2.0 * math.pi * 1000.0 * n / DEFAULT_SAMPLE_RATE_HZ)
    return sine + (1.0 if n > _STEP_DELAY_SAMPLES else 0.0)


def detector_sine(n: int) -> float:
    """1 kHz, 2 V sine (LTspice gets the same samples joined by straight lines)."""
    return 2.0 * math.sin(2.0 * math.pi * 1000.0 * n / DEFAULT_SAMPLE_RATE_HZ)


def am_signal(time_s: float, carrier_hz: float, tone_hz: float) -> float:
    """1 V carrier, 50 % modulated by a sine tone."""
    envelope = 1.0 + 0.5 * math.sin(2.0 * math.pi * tone_hz * time_s)
    return envelope * math.sin(2.0 * math.pi * carrier_hz * time_s)


SUPPLY_V = 9.0


def amplifier_inputs(n: int) -> tuple[float, float]:
    """(signal, supply): a 1 kHz, 50 mV sine and a 9 V supply switched on at sample 0.

    The supply rises from 0 V to 9 V over the first sample, like unit_step.
    """
    signal = 0.05 * math.sin(2.0 * math.pi * 1000.0 * n / DEFAULT_SAMPLE_RATE_HZ)
    return signal, SUPPLY_V * unit_step(n)


def supply_only(n: int) -> float:
    """The 9 V supply alone, switched on at sample 0 like amplifier_inputs."""
    return SUPPLY_V * unit_step(n)


SCHMITT_PEAK_V = 5.0
SCHMITT_RISE_S = 25e-3


def schmitt_inputs(n: int) -> tuple[float, float]:
    """(input, supply): a triangle from 0 V up to 5 V and back in 50 ms, and the 9 V supply."""
    t = n / DEFAULT_SAMPLE_RATE_HZ
    triangle = SCHMITT_PEAK_V * max(0.0, 1.0 - abs(t / SCHMITT_RISE_S - 1.0))
    return triangle, SUPPLY_V * unit_step(n)


TRANSISTOR_PEAK_V = 2.0
TRANSISTOR_RISE_S = 2.5e-3


def transistor_inputs(n: int) -> tuple[float, float]:
    """(input, supply): a triangle from 0 V up to 2 V and back in 5 ms, and the 9 V supply."""
    t = n / DEFAULT_SAMPLE_RATE_HZ
    triangle = TRANSISTOR_PEAK_V * max(0.0, 1.0 - abs(t / TRANSISTOR_RISE_S - 1.0))
    return triangle, SUPPLY_V * unit_step(n)


STATION_HZ = 594e3  # NHK Radio 1 Tokyo (JOAK)
INTERMEDIATE_HZ = 455e3
OSCILLATOR_HZ = STATION_HZ + INTERMEDIATE_HZ
STATION_V = 1e-3  # carrier on the antenna: a strong local station
OSCILLATOR_V = 0.1
SUPPLY_RAMP_S = 50e-6


STATION_TONE_HZ = 5e3


def radio_inputs(station_hz: float, tone_hz: float) -> Callable[[int], tuple[float, float, float]]:
    """(antenna, local oscillator, supply) at SUPERHET_SAMPLE_RATE_HZ, for any one station.

    Antenna: the station at 1 mV, 50 % modulated by the tone. Oscillator: 1049 kHz,
    0.1 V, tuned for 594 kHz. Supply: 0 V to 9 V in a straight line over the first 50 us.
    """

    def inputs(n: int) -> tuple[float, float, float]:
        t = n / SUPERHET_SAMPLE_RATE_HZ
        antenna = STATION_V * am_signal(t, station_hz, tone_hz)
        oscillator = OSCILLATOR_V * math.sin(2.0 * math.pi * OSCILLATOR_HZ * t)
        supply = SUPPLY_V * min(t / SUPPLY_RAMP_S, 1.0)
        return antenna, oscillator, supply

    return inputs


CRYSTAL_RADIO_V = 1.0  # carrier on the antenna of CRYSTAL_RADIO


def crystal_radio_volts(time_s: float) -> float:
    """NHK Radio 1 Tokyo at 1 V, 50 % modulated by a 5 kHz tone."""
    return CRYSTAL_RADIO_V * am_signal(time_s, STATION_HZ, STATION_TONE_HZ)


def crystal_radio_input(n: int) -> float:
    """crystal_radio_volts at SUPERHET_SAMPLE_RATE_HZ."""
    return crystal_radio_volts(n / SUPERHET_SAMPLE_RATE_HZ)


# crystal_radio_volts as LTspice writes it (``time`` in seconds); a test evaluates both
CRYSTAL_RADIO_EXPRESSION = (
    f"{CRYSTAL_RADIO_V:g}*(1+0.5*sin(2*pi*{STATION_TONE_HZ:g}*time))*sin(2*pi*{STATION_HZ:g}*time)"
)


# NHK Radio 1 Tokyo with a 5 kHz tone. LTspice gets the same expressions (spice/superhet.cir).
superhet_inputs = radio_inputs(STATION_HZ, STATION_TONE_HZ)


def step(volts: float) -> Callable[[int], float]:
    """unit_step scaled to ``volts``."""
    return lambda n: volts * unit_step(n)


def sine(freq_hz: float, volts: float, sample_rate_hz: float) -> Callable[[int], float]:
    """A sine of ``volts`` peak that starts from 0 at sample 0."""
    return lambda n: volts * math.sin(2.0 * math.pi * freq_hz * n / sample_rate_hz)


def oversampled(
    signal: Callable[[int], float | tuple[float, ...]], factor: int
) -> Callable[[int], float | tuple[float, ...]]:
    """``signal`` at ``factor`` times the rate: its samples joined by straight lines.

    LTspice gets the same straight lines (PWL), so both see the same input.
    A signal with one value per source keeps one value per source.
    """

    def inputs(n: int) -> float | tuple[float, ...]:
        k, part = divmod(n, factor)
        here, after = signal(k), signal(k + 1)
        if isinstance(here, float | int):
            return here + (after - here) * part / factor
        return tuple(a + (b - a) * part / factor for a, b in zip(here, after, strict=True))

    return inputs
