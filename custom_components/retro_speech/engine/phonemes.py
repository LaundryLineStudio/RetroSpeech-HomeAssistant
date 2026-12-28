"""Phoneme inventory and acoustic targets (British RP reference, adult male).

Voice presets scale these at runtime, so one table serves every character.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Flag, auto

STRESS = "'"


class Kind(Flag):
    """Phoneme classes used by the timing and accent rules."""

    NONE = 0
    VOWEL = auto()
    STOP = auto()
    FRICATIVE = auto()
    AFFRICATE = auto()
    VOICED = auto()
    NASAL = auto()
    LIQUID = auto()
    GLIDE = auto()


@dataclass(frozen=True, slots=True)
class Phoneme:
    """Acoustic target: frequencies in Hz, durations in ms, amplitudes 0..1."""

    name: str
    kind: Kind
    duration: float
    start: tuple[float, float, float]  # F1, F2, F3
    end: tuple[float, float, float]  # differs from start for diphthongs
    voicing: float = 0.0
    frication: float = 0.0
    fric_freq: float = 0.0
    fric_bandwidth: float = 0.0
    burst_freq: float = 0.0
    closure_ms: float = 0.0
    burst_ms: float = 0.0
    aspiration_ms: float = 0.0
    is_vowel: bool = False
    is_voiced: bool = False


PHONEMES: dict[str, Phoneme] = {}


def _add(name: str, kind: Kind, duration: float, start, end=None, **extra) -> None:
    PHONEMES[name] = Phoneme(
        name,
        kind,
        duration,
        start,
        end or start,
        is_vowel=Kind.VOWEL in kind,
        is_voiced=Kind.VOICED in kind,
        **extra,
    )


_NEUTRAL = (500.0, 1450.0, 2500.0)
PAUSE = "Pause"

_add(PAUSE, Kind.NONE, 60, _NEUTRAL)
_add("Q", Kind.NONE, 45, _NEUTRAL)  # glottal stop
_add("H", Kind.NONE, 65, _NEUTRAL)

for _name, _dur, *_f in (
    ("IY", 125, 300, 2150, 2900),  # FLEECE
    ("IH", 75, 390, 1900, 2550),  # KIT
    ("EH", 90, 540, 1750, 2500),  # DRESS
    ("AE", 110, 720, 1550, 2450),  # TRAP
    ("AA", 155, 680, 1080, 2450),  # BATH / PALM / START
    ("OH", 90, 580, 900, 2450),  # LOT
    ("AO", 155, 450, 750, 2450),  # THOUGHT / NORTH / FORCE
    ("UH", 75, 420, 1150, 2300),  # FOOT
    ("UW", 135, 320, 1300, 2250),  # GOOSE
    ("AH", 85, 640, 1200, 2500),  # STRUT
    ("ER", 155, 520, 1400, 2450),  # NURSE
    ("AX", 50, 500, 1450, 2500),  # schwa
):
    _add(_name, Kind.VOWEL | Kind.VOICED, _dur, tuple(_f), voicing=1.0)

for _name, _dur, _start, _end in (
    ("EY", 170, (520, 1850, 2500), (330, 2100, 2750)),  # FACE
    ("AY", 180, (720, 1300, 2450), (380, 1950, 2600)),  # PRICE
    ("OY", 185, (480, 800, 2400), (360, 1950, 2600)),  # CHOICE
    ("AW", 180, (720, 1350, 2450), (420, 1000, 2300)),  # MOUTH
    ("OW", 170, (520, 1350, 2450), (400, 1000, 2300)),  # GOAT
    ("IA", 175, (380, 1950, 2600), (500, 1450, 2500)),  # NEAR
    ("EA", 175, (560, 1700, 2500), (520, 1500, 2500)),  # SQUARE
    ("UA", 175, (400, 1050, 2300), (500, 1400, 2500)),  # CURE
):
    _add(_name, Kind.VOWEL | Kind.VOICED, _dur, _start, _end, voicing=1.0)

# Stops: formants are the locus that neighbouring vowels bend towards.
for _name, _voiced, _f, _burst, _closure, _burst_ms, _asp in (
    ("P", False, (300, 850, 2200), 900, 75, 8, 45),
    ("B", True, (300, 850, 2200), 900, 60, 6, 0),
    ("T", False, (300, 1750, 2650), 4200, 65, 12, 45),
    ("D", True, (300, 1750, 2650), 3800, 55, 9, 0),
    ("K", False, (300, 1900, 2300), 2100, 70, 16, 50),
    ("G", True, (300, 1900, 2300), 2000, 55, 12, 0),
):
    _add(
        _name,
        Kind.STOP | (Kind.VOICED if _voiced else Kind.NONE),
        _closure + _burst_ms + _asp,
        _f,
        voicing=0.25 if _voiced else 0.0,
        burst_freq=_burst,
        closure_ms=_closure,
        burst_ms=_burst_ms,
        aspiration_ms=_asp,
    )

for _name, _voiced, _freq, _closure, _fric_ms in (
    ("CH", False, 2700, 45, 75),
    ("JH", True, 2600, 40, 60),
):
    _add(
        _name,
        Kind.AFFRICATE | Kind.FRICATIVE | (Kind.VOICED if _voiced else Kind.NONE),
        _closure + _fric_ms,
        (300, 1850, 2500),
        voicing=0.35 if _voiced else 0.0,
        frication=0.5 if _voiced else 0.8,
        fric_freq=_freq,
        fric_bandwidth=600,
        closure_ms=_closure,
        burst_ms=_fric_ms,
    )

for _name, _voiced, _dur, _f, _amp, _freq, _bw in (
    ("F", False, 100, (300, 900, 2200), 0.35, 4800, 3000),
    ("V", True, 70, (300, 900, 2200), 0.22, 4800, 3000),
    ("TH", False, 100, (300, 1400, 2600), 0.3, 5000, 3000),
    ("DH", True, 55, (300, 1400, 2600), 0.15, 5000, 3000),
    ("S", False, 115, (300, 1700, 2650), 0.85, 4900, 700),
    ("Z", True, 85, (300, 1700, 2650), 0.5, 4900, 700),
    ("SH", False, 120, (300, 1850, 2500), 0.85, 2600, 600),
    ("ZH", True, 85, (300, 1850, 2500), 0.5, 2600, 600),
):
    _add(
        _name,
        Kind.FRICATIVE | (Kind.VOICED if _voiced else Kind.NONE),
        _dur,
        _f,
        voicing=0.45 if _voiced else 0.0,
        frication=_amp,
        fric_freq=_freq,
        fric_bandwidth=_bw,
    )

for _name, _kind, _dur, _f, _amp in (
    ("M", Kind.NASAL, 75, (280, 1000, 2200), 0.75),
    ("N", Kind.NASAL, 65, (280, 1700, 2600), 0.75),
    ("NG", Kind.NASAL, 80, (280, 2000, 2400), 0.75),
    ("L", Kind.LIQUID, 65, (360, 1050, 2500), 0.85),
    ("LL", Kind.LIQUID, 75, (450, 800, 2400), 0.85),  # dark L
    ("R", Kind.LIQUID, 60, (320, 1100, 1550), 0.85),
    ("W", Kind.GLIDE, 55, (300, 650, 2200), 0.85),
    ("Y", Kind.GLIDE, 50, (270, 2150, 2950), 0.85),
):
    _add(_name, _kind | Kind.VOICED, _dur, _f, voicing=_amp)


def parse_phonemes(text: str) -> tuple[tuple[str, bool], ...]:
    """Parse "H AX L 'OW" into (name, stressed) pairs.

    Raises ValueError for an unknown phoneme.
    """
    result = []
    for token in text.split():
        stressed = token.startswith(STRESS)
        name = token[1:] if stressed else token
        if name not in PHONEMES or name == PAUSE:
            raise ValueError(f"Unknown phoneme {token!r} in {text!r}")
        result.append((name, stressed))
    return tuple(result)
