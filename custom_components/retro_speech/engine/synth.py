"""Cascade formant synthesiser (Klatt-style, simplified) with a retro output stage.

Runs at the voice's own 8-11 kHz rate, crushes to 4-8 bits, then repeats samples
up to 44.1 kHz. The repeats keep the stair-stepped sound of an early-90s sampler,
which smooth resampling would remove.

This is plain Python so that it installs on any Home Assistant without compiling.
The inner loop is written out by hand because function calls would dominate it.
"""

from __future__ import annotations

from array import array
from collections.abc import Iterator
from functools import lru_cache
from math import cos, exp, pi, sin, sqrt
import sys

from .compiler import Segment, Utterance
from .voices import Voice

OUTPUT_RATE = 44100
_FRAME = 16  # samples between coefficient updates
_CASCADE_GAIN = 0.32
_FRICATION_GAIN = 0.25
_NOISE = 2.0 / 65535.0


def _resonator(
    freq: float, bandwidth: float, rate: float
) -> tuple[float, float, float]:
    r = exp(-pi * bandwidth / rate)
    c = -r * r
    b = 2.0 * r * cos(2.0 * pi * freq / rate)
    return 1.0 - b - c, b, c


def _gain_at(
    coefficients: tuple[float, float, float], freq: float, rate: float
) -> float:
    a, b, c = coefficients
    w = 2.0 * pi * freq / rate
    real = 1.0 - b * cos(w) - c * cos(2 * w)
    imaginary = b * sin(w) + c * sin(2 * w)
    return abs(a) / sqrt(real * real + imaginary * imaginary)


@lru_cache(maxsize=32)
def _level_table(bit_depth: int, repeats: int) -> tuple[bytes, ...]:
    """Return the output bytes for each quantiser level, repeated."""
    levels = (1 << (bit_depth - 1)) - 1
    samples = array(
        "h", (round(i * 32767 / levels) for i in range(-levels, levels + 1))
    )
    if sys.byteorder == "big":
        samples.byteswap()
    data = samples.tobytes()
    return tuple(data[i : i + 2] * repeats for i in range(0, len(data), 2))


class FormantSynth:
    """Renders utterances to 16-bit mono PCM at OUTPUT_RATE.

    Filter state carries over between utterances so sentences join smoothly.
    """

    def __init__(self) -> None:
        """Initialize a silent synth."""
        self._rate = 0
        self._noise = 0x1234567
        self._pitch = 0.0
        # Current targets: F1 F2 F3 voicing aspiration frication freq bandwidth nasal
        self._current = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        # phase, period jitter, shimmer, pitch loudness, vibrato phase
        self._source = (0.0, 1.0, 1.0, 2.2, 0.0)
        self._amps = (0.0, 0.0, 0.0)  # voicing, aspiration, frication
        self._filters = (0.0,) * 19
        self._hold = 0.0

    def render(self, utterance: Utterance) -> Iterator[bytes]:
        """Yield PCM for one utterance, a fraction of a second at a time."""
        voice = utterance.voice
        if voice.sample_rate != self._rate:
            self._rate = voice.sample_rate
            self._filters = (0.0,) * 19
        if self._pitch <= 0.0 and utterance.segments:
            self._pitch = utterance.segments[0].pitch_start
        frames = self._frames(voice, utterance.segments)
        while levels := self._run(voice, frames, 160):
            yield self._expand(voice, levels)

    def tail(self, voice: Voice) -> bytes:
        """Return a tenth of a second for the last sound to ring out."""
        silence = [Segment(100.0, 0.0, 0.0, (0.0,) * 3, (0.0,) * 3)]
        silence[0].pitch_start = silence[0].pitch_end = self._pitch
        frames = self._frames(voice, silence, fade=True)
        return self._expand(voice, self._run(voice, frames, 1000))

    def _expand(self, voice: Voice, levels: list[int]) -> bytes:
        """Repeat each sample up to the output rate (zero-order hold)."""
        ratio = OUTPUT_RATE / voice.sample_rate
        whole = int(ratio)
        short = _level_table(voice.bit_depth, whole)
        if ratio == whole:
            return b"".join([short[level] for level in levels])
        long = _level_table(voice.bit_depth, whole + 1)
        extra = ratio - whole
        hold = self._hold
        parts = []
        for level in levels:
            hold += extra
            if hold >= 1.0:
                hold -= 1.0
                parts.append(long[level])
            else:
                parts.append(short[level])
        self._hold = hold
        return b"".join(parts)

    def _frames(
        self, voice: Voice, segments: list[Segment], fade: bool = False
    ) -> Iterator[tuple[float, ...]]:
        """Yield the control parameters for each 16-sample frame."""
        frame_ms = _FRAME * 1000.0 / self._rate
        shift = voice.formant_shift
        elapsed = 0.0
        for segment in segments:
            before = self._current
            if segment.frication > 0:
                freq = segment.fric_freq * (0.5 + 0.5 * shift)
                bandwidth = segment.fric_bandwidth
            else:
                freq, bandwidth = before[6], before[7]
            duration = segment.duration
            while elapsed < duration:
                k = elapsed / duration
                shape = amount = 1.0
                if elapsed < segment.glide:
                    x = elapsed / segment.glide
                    shape = x * x * (3.0 - 2.0 * x)
                if elapsed < segment.amp_glide:
                    amount = elapsed / segment.amp_glide
                self._pitch = (
                    segment.pitch_start + (segment.pitch_end - segment.pitch_start) * k
                )
                if fade:
                    formants = before[:3]
                    nasal = before[8]
                else:
                    formants = tuple(
                        b + ((s + (e - s) * k) * shift - b) * shape
                        for b, s, e in zip(
                            before[:3], segment.start, segment.end, strict=True
                        )
                    )
                    nasal = before[8] + (segment.nasal - before[8]) * shape
                self._current = (
                    *(formants if formants[0] > 0 else (500.0, 1450.0, 2500.0)),
                    before[3] + (segment.voicing - before[3]) * amount,
                    before[4] + (segment.aspiration - before[4]) * amount,
                    before[5] + (segment.frication - before[5]) * amount,
                    *((freq, bandwidth) if freq > 0 else (3000.0, 1000.0)),
                    nasal,
                )
                elapsed += frame_ms
                yield self._current
            elapsed -= duration

    def _run(
        self, voice: Voice, frames: Iterator[tuple[float, ...]], max_frames: int
    ) -> list[int]:
        """Run the synth for up to max_frames and return quantiser levels."""
        rate = self._rate
        nyquist = rate * 0.45
        inverse_rate = 1.0 / rate
        jitter, shimmer = voice.jitter, voice.shimmer
        vibrato_step = voice.vibrato_rate * inverse_rate
        vibrato_depth = voice.vibrato_depth
        open_quotient = voice.open_quotient
        inverse_open = 1.0 / open_quotient
        smoothing = 0.15 + 0.85 * voice.brightness
        breath_open = voice.breathiness * 1.2
        breath_closed = breath_open * 0.35
        buzz = 1.0 - voice.whisper
        whisper = voice.whisper * 0.5
        gain = voice.drive * voice.volume
        levels = (1 << (voice.bit_depth - 1)) - 1
        centre = levels + 0.5

        fourth = 3400.0 * voice.formant_shift
        use_fourth = fourth < nyquist
        a4, b4, c4 = _resonator(min(fourth, nyquist), 260.0, rate)
        ap, bp, cp = _resonator(270.0, 100.0, rate)

        noise = self._noise
        phase, period, shim, loudness, vibrato = self._source
        (
            tilt, z1, z2, p1, p2, r11, r12, r21, r22, r31, r32, r41, r42,
            f1, f2, fric_last, pre_last, dc_in, dc_out,
        ) = self._filters  # fmt: skip
        voicing, aspiration, frication = self._amps
        output: list[int] = []
        append = output.append

        for _ in range(max_frames):
            if (frame := next(frames, None)) is None:
                break
            nasal = min(1.0, frame[8] + voice.nasality * 0.5)
            a1, b1, c1 = _resonator(min(frame[0], nyquist), 70.0 + 60.0 * nasal, rate)
            a2, b2, c2 = _resonator(min(frame[1], nyquist), 95.0, rate)
            a3, b3, c3 = _resonator(min(frame[2], nyquist), 150.0, rate)
            az, bz, cz = _resonator(270.0 + 200.0 * nasal, 120.0, rate)
            az = 1.0 / az
            bz *= az
            cz *= az
            fric_freq = min(frame[6], nyquist)
            fric = _resonator(fric_freq, frame[7], rate)
            af, bf, cf = fric
            fric_norm = 1.0 / max(1e-3, _gain_at(fric, fric_freq, rate))
            voicing_step = (frame[3] - voicing) / _FRAME
            aspiration_step = (frame[4] - aspiration) / _FRAME
            frication_step = (frame[5] - frication) / _FRAME
            base_pitch = self._pitch

            for _ in range(_FRAME):
                voicing += voicing_step
                aspiration += aspiration_step
                frication += frication_step

                # Glottal source: derivative of an x^2 - x^3 flow pulse.
                pitch = base_pitch * period
                if vibrato_depth:
                    vibrato += vibrato_step
                    if vibrato > 1.0:
                        vibrato -= 1.0
                    pitch *= 1.0 + vibrato_depth * sin(vibrato * 6.2831853)
                phase += pitch * inverse_rate
                if phase >= 1.0:
                    phase -= 1.0
                    noise ^= (noise << 13) & 0xFFFFFFFF
                    noise ^= noise >> 17
                    noise ^= (noise << 5) & 0xFFFFFFFF
                    period = 1.0 + jitter * ((noise & 0xFFFF) * _NOISE - 1.0)
                    # Low voices have fewer pulses, so make each one louder.
                    loudness = 2.2 * sqrt(120.0 / (pitch if pitch > 50.0 else 50.0))
                    noise ^= (noise << 13) & 0xFFFFFFFF
                    noise ^= noise >> 17
                    noise ^= (noise << 5) & 0xFFFFFFFF
                    shim = 1.0 + shimmer * ((noise & 0xFFFF) * _NOISE - 1.0)
                noise ^= (noise << 13) & 0xFFFFFFFF
                noise ^= noise >> 17
                noise ^= (noise << 5) & 0xFFFFFFFF
                n = (noise & 0xFFFF) * _NOISE - 1.0
                if phase < open_quotient:
                    x = phase * inverse_open
                    tilt += smoothing * (x * (2.0 - 3.0 * x) * loudness - tilt)
                    breath = n * breath_open
                else:
                    tilt -= smoothing * tilt
                    breath = n * breath_closed
                x = (tilt * shim * buzz + breath) * voicing + n * (
                    aspiration * 0.6 + voicing * whisper
                )

                # Vocal tract: nasal zero and pole, then the formants in series.
                y = az * x - bz * z1 - cz * z2
                z2 = z1
                z1 = x
                y = ap * y + bp * p1 + cp * p2
                p2 = p1
                p1 = y
                y = a1 * y + b1 * r11 + c1 * r12
                r12 = r11
                r11 = y
                y = a2 * y + b2 * r21 + c2 * r22
                r22 = r21
                r21 = y
                y = a3 * y + b3 * r31 + c3 * r32
                r32 = r31
                r31 = y
                if use_fourth:
                    y = a4 * y + b4 * r41 + c4 * r42
                    r42 = r41
                    r41 = y
                # Pre-emphasis keeps speech intelligible after the bit crush.
                s = (y - 0.8 * pre_last) * _CASCADE_GAIN
                pre_last = y

                # Frication: noise through one resonance, differenced to stay bright.
                x = af * n * frication * fric_norm + bf * f1 + cf * f2
                f2 = f1
                f1 = x
                s += (x - fric_last) * _FRICATION_GAIN
                fric_last = x

                # DC block, drive, soft clip, quantise.
                dc_out = s - dc_in + 0.995 * dc_out
                dc_in = s
                s = dc_out * gain
                if s > 1.0:
                    s = 1.0
                elif s < -1.0:
                    s = -1.0
                append(int(s * (1.5 - 0.5 * s * s) * levels + centre))

        self._noise = noise
        self._source = (phase, period, shim, loudness, vibrato)
        self._filters = (
            tilt, z1, z2, p1, p2, r11, r12, r21, r22, r31, r32, r41, r42,
            f1, f2, fric_last, pre_last, dc_in, dc_out,
        )  # fmt: skip
        self._amps = (voicing, aspiration, frication)
        return output
