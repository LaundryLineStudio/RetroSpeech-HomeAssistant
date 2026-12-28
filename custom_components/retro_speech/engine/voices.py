"""Voice presets: each character is a couple of dozen numbers plus accent rules."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import IntFlag, auto


class Accent(IntFlag):
    """Accent rules applied to the phoneme stream."""

    NONE = 0
    NON_RHOTIC = auto()  # drop R unless a vowel follows ("car" = "cah")
    BROAD_A = auto()  # BATH words use the long "ah"
    H_DROPPING = auto()  # 'ouse, 'ello
    TH_FRONTING = auto()  # think -> fink, brother -> bruvver
    GLOTTAL_T = auto()  # butter -> bu'er
    L_VOCALISATION = auto()  # milk -> miwk
    DIPHTHONG_SHIFT = auto()  # Cockney: mate -> mite, price -> proice
    INITIAL_FRICATIVE_VOICING = auto()  # West Country: sea -> zea
    PRICE_TO_CHOICE = auto()  # West Country "oi be"
    DARK_L = auto()  # velarised L after vowels
    FOOT_STRUT = auto()  # Northern English "luv"
    MONOPHTHONGS = auto()  # FACE and GOAT as long pure vowels
    TH_STOPPING = auto()  # Irish: think -> tink, the -> de


@dataclass(frozen=True, slots=True)
class Voice:
    """Everything that makes a character sound like themselves."""

    name: str
    base_pitch: float = 110.0  # Hz
    pitch_range: float = 0.4  # 0 = monotone robot, 1 = very sing-song
    speed: float = 1.0
    jitter: float = 0.01  # per-period pitch wobble (gravel)
    shimmer: float = 0.03  # per-period loudness wobble
    vibrato_rate: float = 0.0  # Hz
    vibrato_depth: float = 0.0  # fraction of pitch
    formant_shift: float = 1.0  # ~0.9 big chest, ~1.15 child
    breathiness: float = 0.05
    open_quotient: float = 0.6  # lower = brighter and buzzier
    brightness: float = 0.7
    nasality: float = 0.0
    whisper: float = 0.0  # replaces the voice buzz with breath noise
    sample_rate: int = 11025
    bit_depth: int = 8
    drive: float = 1.2
    volume: float = 0.8
    accent: Accent = Accent.NON_RHOTIC | Accent.BROAD_A | Accent.DARK_L

    def scaled(self, pitch: float = 1.0, speed: float = 1.0) -> Voice:
        """Return this voice with its pitch and speed multiplied."""
        return replace(
            self, base_pitch=self.base_pitch * pitch, speed=self.speed * speed
        )


BUILT_IN_VOICES: tuple[Voice, ...] = (
    # Plummy RP butler: deep, slow, measured, very proper.
    Voice(
        name="butler",
        base_pitch=92,
        pitch_range=0.35,
        speed=0.88,
        jitter=0.008,
        formant_shift=0.96,
        breathiness=0.06,
        open_quotient=0.55,
        brightness=0.65,
        sample_rate=11025,
        bit_depth=8,
        drive=1.2,
        accent=(Accent.NON_RHOTIC | Accent.BROAD_A | Accent.DARK_L),
    ),
    # Cockney street urchin: high, quick, every Cockney rule switched on.
    Voice(
        name="urchin",
        base_pitch=175,
        pitch_range=0.65,
        speed=1.15,
        jitter=0.015,
        formant_shift=1.14,
        breathiness=0.08,
        open_quotient=0.5,
        brightness=0.8,
        nasality=0.2,
        sample_rate=11025,
        bit_depth=8,
        drive=1.5,
        accent=(
            Accent.NON_RHOTIC
            | Accent.BROAD_A
            | Accent.H_DROPPING
            | Accent.TH_FRONTING
            | Accent.GLOTTAL_T
            | Accent.L_VOCALISATION
            | Accent.DIPHTHONG_SHIFT
        ),
    ),
    # Dowager duchess: high, breathy, swooping aristocratic pitch with a tremble.
    Voice(
        name="duchess",
        base_pitch=200,
        pitch_range=0.85,
        speed=0.85,
        jitter=0.01,
        vibrato_rate=5.5,
        vibrato_depth=0.025,
        formant_shift=1.17,
        breathiness=0.22,
        open_quotient=0.7,
        brightness=0.55,
        sample_rate=11025,
        bit_depth=8,
        drive=1.1,
        accent=(Accent.NON_RHOTIC | Accent.BROAD_A | Accent.DARK_L),
    ),
    # West Country sea captain: low, gravelly, rhotic "arr", crunchier 8 kHz / 6-bit.
    Voice(
        name="captain",
        base_pitch=78,
        pitch_range=0.5,
        speed=0.95,
        jitter=0.045,
        shimmer=0.1,
        formant_shift=0.92,
        breathiness=0.12,
        open_quotient=0.45,
        brightness=0.75,
        sample_rate=8000,
        bit_depth=6,
        drive=1.8,
        accent=(
            Accent.INITIAL_FRICATIVE_VOICING
            | Accent.PRICE_TO_CHOICE
            | Accent.H_DROPPING
            | Accent.DARK_L
        ),
    ),
    # Kindly country vicar: gentle, warm, mid pitch, a sing-song sermon lilt.
    Voice(
        name="vicar",
        base_pitch=125,
        pitch_range=0.7,
        speed=0.92,
        jitter=0.006,
        formant_shift=1.0,
        breathiness=0.1,
        open_quotient=0.65,
        brightness=0.55,
        sample_rate=11025,
        bit_depth=8,
        drive=1.5,
        accent=(Accent.NON_RHOTIC | Accent.BROAD_A | Accent.DARK_L),
    ),
    # Hedge witch / crone: old, shaky, nasal and cackly, rustic speech.
    Voice(
        name="crone",
        base_pitch=185,
        pitch_range=0.9,
        speed=0.9,
        jitter=0.06,
        shimmer=0.15,
        vibrato_rate=7,
        vibrato_depth=0.04,
        formant_shift=1.08,
        breathiness=0.3,
        open_quotient=0.45,
        brightness=0.8,
        nasality=0.6,
        sample_rate=11025,
        bit_depth=7,
        drive=2.1,
        accent=(
            Accent.NON_RHOTIC
            | Accent.H_DROPPING
            | Accent.PRICE_TO_CHOICE
            | Accent.DARK_L
        ),
    ),
    # Highland gamekeeper: Scottish, rhotic, pure vowels, steady and gruff.
    Voice(
        name="highlander",
        base_pitch=98,
        pitch_range=0.45,
        speed=1.0,
        jitter=0.02,
        shimmer=0.05,
        formant_shift=0.95,
        breathiness=0.08,
        open_quotient=0.5,
        brightness=0.75,
        sample_rate=11025,
        bit_depth=8,
        drive=1.4,
        accent=Accent.MONOPHTHONGS | Accent.DARK_L,
    ),
    # Yorkshire mill worker: flat Northern vowels, short "bath", dropped H's, blunt delivery.
    Voice(
        name="millworker",
        base_pitch=112,
        pitch_range=0.3,
        speed=1.05,
        jitter=0.015,
        formant_shift=1.0,
        breathiness=0.06,
        open_quotient=0.5,
        brightness=0.75,
        sample_rate=11025,
        bit_depth=8,
        drive=1.4,
        accent=(
            Accent.NON_RHOTIC
            | Accent.FOOT_STRUT
            | Accent.MONOPHTHONGS
            | Accent.H_DROPPING
            | Accent.GLOTTAL_T
        ),
    ),
    # Welsh bard: very musical pitch, quick and bright, pure vowels.
    Voice(
        name="bard",
        base_pitch=135,
        pitch_range=1.1,
        speed=1.05,
        jitter=0.008,
        formant_shift=1.03,
        breathiness=0.05,
        open_quotient=0.55,
        brightness=0.8,
        sample_rate=11025,
        bit_depth=8,
        drive=1.2,
        accent=Accent.NON_RHOTIC | Accent.MONOPHTHONGS,
    ),
    # Irish rogue: charming, rhotic, "tink" and "de", lively swing.
    Voice(
        name="rogue",
        base_pitch=118,
        pitch_range=0.75,
        speed=1.1,
        jitter=0.012,
        formant_shift=1.02,
        breathiness=0.07,
        open_quotient=0.55,
        brightness=0.75,
        sample_rate=11025,
        bit_depth=8,
        drive=1.3,
        accent=Accent.TH_STOPPING | Accent.MONOPHTHONGS,
    ),
    # Bridge troll / giant: enormous chest, very low and slow, crushed to 8 kHz / 6-bit.
    Voice(
        name="troll",
        base_pitch=58,
        pitch_range=0.4,
        speed=0.72,
        jitter=0.05,
        shimmer=0.12,
        formant_shift=0.8,
        breathiness=0.15,
        open_quotient=0.4,
        brightness=0.85,
        sample_rate=8000,
        bit_depth=6,
        drive=2.0,
        accent=(
            Accent.H_DROPPING
            | Accent.TH_FRONTING
            | Accent.PRICE_TO_CHOICE
            | Accent.DARK_L
        ),
    ),
    # Fairy / sprite: tiny, very high and quick, bright and giggly.
    Voice(
        name="sprite",
        base_pitch=290,
        pitch_range=0.8,
        speed=1.3,
        jitter=0.01,
        vibrato_rate=9,
        vibrato_depth=0.02,
        formant_shift=1.32,
        breathiness=0.15,
        open_quotient=0.6,
        brightness=0.7,
        sample_rate=11025,
        bit_depth=8,
        drive=1.1,
        accent=(Accent.NON_RHOTIC | Accent.BROAD_A | Accent.DARK_L),
    ),
    # Spectre: a slow, wavering whisper from beyond the grave.
    Voice(
        name="ghost",
        base_pitch=140,
        pitch_range=0.5,
        speed=0.75,
        jitter=0.02,
        vibrato_rate=3,
        vibrato_depth=0.05,
        formant_shift=1.05,
        breathiness=0.4,
        open_quotient=0.7,
        brightness=0.5,
        whisper=0.8,
        sample_rate=11025,
        bit_depth=8,
        drive=1.2,
        accent=(Accent.NON_RHOTIC | Accent.BROAD_A | Accent.DARK_L),
    ),
    # Clockwork automaton: dead-flat monotone, buzzy, 4-bit Victorian machinery.
    Voice(
        name="automaton",
        base_pitch=100,
        pitch_range=0,
        speed=0.9,
        jitter=0,
        shimmer=0,
        formant_shift=1.0,
        breathiness=0,
        open_quotient=0.3,
        brightness=1,
        sample_rate=8000,
        bit_depth=4,
        drive=1.3,
        accent=Accent.NON_RHOTIC | Accent.BROAD_A,
    ),
)

VOICES: dict[str, Voice] = {voice.name: voice for voice in BUILT_IN_VOICES}
