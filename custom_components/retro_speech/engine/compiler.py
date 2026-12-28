"""Text with inline tags -> phonemes -> accent rules -> prosody -> synth segments.

Works one sentence at a time, so text of any length can be streamed.

Inline tags (case-insensitive):
  [voice:butler]   switch character
  [pitch:1.2]      pitch multiplier from here on
  [rate:0.8]       speed multiplier from here on
  [pause:500]      silence in ms
  [ph:H AX L 'OW]  speak raw phonemes
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from itertools import pairwise
import re

from .letter_to_sound import Pronouncer, Word
from .phonemes import PAUSE, PHONEMES, Kind, parse_phonemes
from .voices import VOICES, Accent, Voice

TAG_RE = re.compile(
    r"\[\s*(voice|pitch|rate|pause|ph)\s*[:=]\s*([^\]]*?)\s*\]", re.IGNORECASE
)
_TOKEN_RE = re.compile(
    TAG_RE.pattern
    + r"|(?P<word>[A-Za-z][A-Za-z'\u2019]*)|(?P<number>[0-9]+)|(?P<end>[.!?\u2026][.!?]*)"
    r"|(?P<comma>,)|(?P<break>[;:\u2014()])|(?P<dash>-(?= ))|(?P<paragraph>\n(?=\n))"
    r"|(?P<space>[ \n])",
    re.IGNORECASE,
)
_ABBREVIATIONS = {"MR", "MRS", "DR", "ST"}
_MAX_PHONES = 860  # a sentence longer than this is split at the next space

_ONES = [
    "ZERO",
    "ONE",
    "TWO",
    "THREE",
    "FOUR",
    "FIVE",
    "SIX",
    "SEVEN",
    "EIGHT",
    "NINE",
    "TEN",
    "ELEVEN",
    "TWELVE",
    "THIRTEEN",
    "FOURTEEN",
    "FIFTEEN",
    "SIXTEEN",
    "SEVENTEEN",
    "EIGHTEEN",
    "NINETEEN",
]
_TENS = ["TWENTY", "THIRTY", "FORTY", "FIFTY", "SIXTY", "SEVENTY", "EIGHTY", "NINETY"]

_NEUTRAL_FORMANTS = (500.0, 1450.0, 2500.0)
_APPROXIMANTS = Kind.LIQUID | Kind.GLIDE
_SONORANTS = Kind.VOWEL | Kind.NASAL | _APPROXIMANTS
_STOPS = Kind.STOP | Kind.AFFRICATE


def number_words(number: int) -> list[str]:
    """Return the British English words for a number ("a hundred and one")."""
    words: list[str] = []
    for size, name in (
        (1_000_000_000, "BILLION"),
        (1_000_000, "MILLION"),
        (1000, "THOUSAND"),
    ):
        if number >= size:
            words += [*number_words(number // size), name]
            number %= size
            if number == 0:
                return words
            if number < 100:
                words.append("AND")
    if number >= 100:
        words += [_ONES[number // 100], "HUNDRED"]
        number %= 100
        if number == 0:
            return words
        words.append("AND")
    if number >= 20:
        words.append(_TENS[number // 10 - 2])
        number %= 10
        if number == 0:
            return words
    words.append(_ONES[number])
    return words


@dataclass(slots=True)
class Phone:
    """One phoneme in the stream being compiled."""

    name: str
    stressed: bool = False
    word_start: bool = False
    function: bool = False
    pause_ms: float = 0.0

    @property
    def is_vowel(self) -> bool:
        """Return if this is a vowel."""
        return PHONEMES[self.name].is_vowel


@dataclass(slots=True)
class Segment:
    """Parameter targets the synth glides between."""

    duration: float
    glide: float  # formant glide time from the previous segment
    amp_glide: float  # amplitude glide time (short = crisp stops)
    start: tuple[float, float, float]
    end: tuple[float, float, float]
    voicing: float = 0.0
    aspiration: float = 0.0
    frication: float = 0.0
    fric_freq: float = 0.0
    fric_bandwidth: float = 0.0
    nasal: float = 0.0
    pitch_start: float = 0.0
    pitch_end: float = 0.0


@dataclass(slots=True)
class Utterance:
    """A compiled chunk of speech, normally one sentence."""

    voice: Voice
    segments: list[Segment] = field(default_factory=list)


class SpeechCompiler:
    """Compiles text, remembering voice, pitch and rate between calls."""

    def __init__(
        self,
        voice: Voice,
        voices: Mapping[str, Voice] = VOICES,
        pronounce: Pronouncer | None = None,
    ) -> None:
        """Initialize with the starting voice and the voices tags can switch to."""
        self.voice = voice
        self._voices = voices
        self._pronounce = pronounce or Pronouncer()
        self._pitch = 1.0
        self._rate = 1.0

    def compile(self, text: str) -> Iterator[Utterance]:
        """Yield one utterance per sentence."""
        for phones, ending in self._sentences(text):
            _assign_stress(phones)
            phones = _apply_accent(phones, self.voice.accent)
            yield self._build(phones, ending)

    def transcribe(self, text: str) -> str:
        """Return the phonemes the text produces, for debugging pronunciation."""
        parts: list[str] = []
        for phones, _ in self._sentences(text):
            _assign_stress(phones)
            for phone in _apply_accent(phones, self.voice.accent):
                if phone.name == PAUSE:
                    parts.append("|")
                    continue
                if phone.word_start and parts:
                    parts.append("")
                parts.append(f"{"'" if phone.stressed else ''}{phone.name}")
        return " ".join(parts).strip()

    # ---------------------------------------------------------------- reading

    def _sentences(self, text: str) -> Iterator[tuple[list[Phone], str]]:
        """Split text into phoneme lists with their ending ('.', '?', '!' or '')."""
        phones: list[Phone] = []
        abbreviation = False  # the previous token was "Mr" or similar

        def pause(ms: float) -> None:
            if not phones:
                return
            if phones[-1].name == PAUSE:
                phones[-1].pause_ms = max(phones[-1].pause_ms, ms)
            else:
                phones.append(Phone(PAUSE, pause_ms=ms))

        def speak(word: Word) -> None:
            phones.extend(
                Phone(name, stressed, index == 0, word.function)
                for index, (name, stressed) in enumerate(word.phones)
            )

        for match in _TOKEN_RE.finditer(text):
            kind = match.lastgroup
            was_abbreviation, abbreviation = abbreviation, False
            if tag := match[1]:
                tag = tag.lower()
                if tag == "voice":
                    if (voice := self._voices.get(match[2].lower())) is None:
                        continue
                    if phones:
                        yield phones, ""
                        phones = []
                    self.voice = voice
                else:
                    self._tag(tag, match[2], phones, speak)
            elif kind == "word":
                word = match["word"].upper().replace("\u2019", "'")
                abbreviation = word in _ABBREVIATIONS
                speak(self._pronounce(word))
            elif kind == "number":
                for word in number_words(int(match["number"][:12])):
                    speak(self._pronounce(word))
            elif kind == "comma":
                pause(170)
            elif kind == "break":
                pause(230)
            elif kind == "dash":
                pause(200)
            elif kind == "end":
                mark = match["end"][0]
                if not phones or (match["end"] == "." and was_abbreviation):
                    continue
                pause(500 if mark == "\u2026" else 380)
                yield phones, "." if mark == "\u2026" else mark
                phones = []
            elif kind == "paragraph":
                if phones:
                    pause(350)
                    yield phones, "."
                    phones = []
            elif len(phones) > _MAX_PHONES:  # space in a very long sentence
                pause(120)
                yield phones, ""
                phones = []
        if phones:
            pause(300)
            yield phones, "."

    def _tag(self, tag: str, value: str, phones: list[Phone], speak) -> None:
        if tag == "ph":
            try:
                speak(Word(parse_phonemes(value.upper())))
            except ValueError:
                return
            return
        number = re.match(r"[+-]?\d*\.?\d+", value)
        if number is None:
            return
        amount = float(number[0])
        if tag == "pause":
            phones.append(Phone(PAUSE, pause_ms=min(max(amount, 0.0), 5000.0)))
        elif tag == "pitch":
            self._pitch = min(max(amount, 0.25), 4.0)
        elif tag == "rate":
            self._rate = min(max(amount, 0.25), 4.0)

    # -------------------------------------------------- timing, segments, pitch

    def _build(self, phones: list[Phone], ending: str) -> Utterance:
        voice = self.voice
        phrase_final = _phrase_final(phones)
        durations = _durations(phones, phrase_final, max(0.2, voice.speed * self._rate))
        vowels = [i for i, phone in enumerate(phones) if phone.is_vowel]
        utterance = Utterance(voice)
        segments = utterance.segments
        anchors: list[tuple[float, float]] = []  # (time, pitch offset)
        time = 0.0
        vowel_index = 0
        first_stress = True

        for i, phone in enumerate(phones):
            duration = durations[i]
            added = [
                segment
                for segment in _segments(phones, i, duration)
                if segment.duration > 0.5
            ]
            segments.extend(added)
            if phone.name == PAUSE:
                first_stress = True

            if phone.is_vowel and added:
                progress = vowel_index / (len(vowels) - 1) if len(vowels) > 1 else 0.0
                shape = 0.12 - 0.22 * progress
                if phone.stressed:
                    shape += 0.38 if first_stress else 0.22
                    first_stress = False
                else:
                    shape -= 0.05
                early, late = time + duration * 0.2, time + duration
                if i == vowels[-1]:
                    if ending == "?":
                        first, last = shape, 0.65
                    elif not ending:
                        first, last = shape, shape + 0.1
                    else:
                        first, last = max(shape, 0.12), -0.32
                    anchors += [(early, first), (late, last)]
                elif phrase_final[i]:  # continuation rise before a comma
                    anchors += [(early, shape), (late, shape + 0.12)]
                else:
                    anchors.append((time + duration * 0.5, shape))
                vowel_index += 1

            time += sum(segment.duration for segment in added)

        pitch = voice.base_pitch * self._pitch
        pitch_range = voice.pitch_range * (1.4 if ending == "!" else 1.0)
        time = 0.0
        for segment in segments:
            segment.pitch_start = pitch * (
                1 + pitch_range * _interpolate(anchors, time)
            )
            time += segment.duration
            segment.pitch_end = pitch * (1 + pitch_range * _interpolate(anchors, time))
        return utterance


def _interpolate(anchors: list[tuple[float, float]], time: float) -> float:
    if not anchors:
        return 0.0
    if time <= anchors[0][0]:
        return anchors[0][1]
    for (t0, v0), (t1, v1) in pairwise(anchors):
        if time <= t1:
            return v0 + (v1 - v0) * ((time - t0) / (t1 - t0) if t1 > t0 else 1.0)
    return anchors[-1][1]


def _phrase_final(phones: list[Phone]) -> list[bool]:
    """Mark phonemes with no further vowel before the next pause."""
    result = [False] * len(phones)
    final = True
    for i in range(len(phones) - 1, -1, -1):
        result[i] = final
        if phones[i].name == PAUSE:
            final = True
        elif phones[i].is_vowel:
            final = False
    return result


def _durations(
    phones: list[Phone], phrase_final: list[bool], speed: float
) -> list[float]:
    result = []
    for i, phone in enumerate(phones):
        if phone.name == PAUSE:
            result.append(phone.pause_ms)
            continue
        previous = phones[i - 1] if i > 0 else None
        following = phones[i + 1] if i + 1 < len(phones) else None
        duration = PHONEMES[phone.name].duration
        if phone.is_vowel:
            if phone.stressed:
                duration *= 1.15
            elif phone.name != "AX":
                duration *= 0.72
            if phone.function:
                duration *= 0.75
            if following:
                data = PHONEMES[following.name]
                if data.is_voiced and not data.is_vowel:
                    duration *= 1.1
                elif Kind.STOP in data.kind and not data.is_voiced:
                    duration *= 0.85
        elif any(
            other and not other.is_vowel and other.name != PAUSE
            for other in (previous, following)
        ):
            duration *= 0.8  # consonant cluster
        if phrase_final[i]:
            duration *= 1.35 if phone.is_vowel else 1.15
        result.append(duration / speed)
    return result


# ---------------------------------------------------------------- phoneme passes


def _assign_stress(phones: list[Phone]) -> None:
    """Stress one vowel in every content word that has no stress marked."""
    start = 0
    while start < len(phones):
        if phones[start].name == PAUSE:
            start += 1
            continue
        end = start + 1
        while (
            end < len(phones)
            and not phones[end].word_start
            and phones[end].name != PAUSE
        ):
            end += 1
        word = phones[start:end]
        start = end
        if word[0].function or any(phone.stressed for phone in word):
            continue
        full = [i for i, p in enumerate(word) if p.is_vowel and p.name != "AX"][:2]
        if not full:
            continue
        pick = full[0]
        if len(full) == 2 and word[pick].name == "IH":
            names = [phone.name for phone in word]
            second = full[1]
            exact = pick == 0 and names[1:3] in (["K", "S"], ["G", "Z"])
            # unstressed prefixes: be-, de-, re-, pre-
            prefix = (pick == 1 and names[0] in ("B", "D", "R")) or (
                pick == 2 and names[:2] == ["P", "R"]
            )
            if exact or (prefix and names[second : second + 2] != ["IH", "NG"]):
                pick = second
        word[pick].stressed = True


_R_COLOURING = {
    "EH": "EA",
    "EY": "EA",
    "IH": "IA",
    "IY": "IA",
    "UH": "UA",
    "UW": "UA",
    "OW": "AO",
    "OH": "AO",
    "AE": "AA",
    "AH": "AA",
}


def _apply_accent(phones: list[Phone], accent: Accent) -> list[Phone]:
    """Apply the voice's accent rules and return the new phoneme list."""
    # Deletions and insertions first: H-dropping and non-rhotic R.
    result: list[Phone] = []
    for i, phone in enumerate(phones):
        following = phones[i + 1] if i + 1 < len(phones) else None
        if (
            phone.name == "H"
            and phone.word_start
            and following
            and Accent.H_DROPPING in accent
        ):
            following.word_start = True
            following.function |= phone.function
            continue
        if (
            phone.name == "R"
            and Accent.NON_RHOTIC in accent
            and not (following and following.is_vowel)
            and result
            and result[-1].is_vowel
        ):
            previous = result[-1]
            if previous.name in ("AY", "AW", "OY"):
                result.append(Phone("AX"))
            else:
                previous.name = _R_COLOURING.get(previous.name, previous.name)
            continue
        result.append(phone)

    for i, phone in enumerate(result):
        phone.name = _substitute(result, i, accent)
    return result


def _substitute(phones: list[Phone], i: int, accent: Accent) -> str:
    """Return the accented version of one phoneme."""
    phone = phones[i]
    name = phone.name
    following = phones[i + 1] if i + 1 < len(phones) else None
    after = phones[i + 2] if i + 2 < len(phones) else None
    next_name = following.name if following else PAUSE
    after_name = after.name if after else PAUSE
    next_vowel = following is not None and following.is_vowel

    if Accent.TH_FRONTING in accent:
        if name == "TH":
            return "F"
        if name == "DH" and not phone.word_start:
            return "V"
    if (
        Accent.INITIAL_FRICATIVE_VOICING in accent
        and phone.word_start
        and name in ("S", "F", "TH")
        and (next_vowel or next_name in ("L", "R", "W"))
    ):
        return {"S": "Z", "F": "V", "TH": "DH"}[name]
    if Accent.BROAD_A in accent and name == "AE":
        ends_word = after is None or after.word_start or after_name == PAUSE
        last = phones[i + 3] if i + 3 < len(phones) else None
        if (
            next_name in ("F", "TH")
            or (next_name == "S" and (after_name in ("T", "P", "K") or ends_word))
            or (next_name == "N" and after_name in ("S", "CH"))
            or (
                next_name == "N"
                and after_name == "T"
                and (last is None or last.word_start or last.name == PAUSE)
            )
        ):
            return "AA"
    if Accent.GLOTTAL_T in accent and name == "T" and not phone.word_start and i > 0:
        previous = phones[i - 1]
        if (
            (previous.is_vowel or previous.name in ("L", "N", "R"))
            and not (next_vowel and following.stressed)
            and next_name not in ("R", "S", "Y", "W")
        ):
            return "Q"
    if name == "L" and not next_vowel and i > 0 and phones[i - 1].is_vowel:
        if Accent.L_VOCALISATION in accent:
            return "W"
        if Accent.DARK_L in accent:
            return "LL"
    if Accent.DIPHTHONG_SHIFT in accent and name in ("EY", "AY", "OW", "AW"):
        return {"EY": "AY", "AY": "OY", "OW": "AW", "AW": "AA"}[name]
    if Accent.PRICE_TO_CHOICE in accent and name == "AY":
        return "OY"
    if Accent.TH_STOPPING in accent and name in ("TH", "DH"):
        return {"TH": "T", "DH": "D"}[name]
    if Accent.FOOT_STRUT in accent and name == "AH":
        return "UH"
    if Accent.MONOPHTHONGS in accent and name in ("EY", "OW"):
        return {"EY": "EA", "OW": "AO"}[name]
    return name


# -------------------------------------------------------------------- segments


def _segments(phones: list[Phone], i: int, duration: float) -> Iterator[Segment]:
    """Yield the synth segments for one phoneme."""
    name = phones[i].name
    data = PHONEMES[name]
    kind = data.kind
    if name in (PAUSE, "Q"):
        shape = PHONEMES[phones[i - 1].name].end if i > 0 else _NEUTRAL_FORMANTS
        yield Segment(duration, 30.0, 4.0 if name == "Q" else 15.0, shape, shape)
    elif kind & _SONORANTS:
        yield Segment(
            duration,
            min(duration * 0.45, 45.0) if data.is_vowel else min(duration * 0.6, 30.0),
            8.0 if Kind.NASAL in kind else 12.0,
            data.start,
            data.end,
            voicing=data.voicing,
            nasal=1.0 if Kind.NASAL in kind else 0.0,
        )
    elif name == "H":
        shape = _next_vowel_formants(phones, i)
        yield Segment(duration, 10.0, 10.0, shape, shape, aspiration=0.7)
    elif kind & _STOPS:
        yield from _stop_segments(phones, i, duration)
    else:
        shape = _locus(phones, i)
        yield Segment(
            duration,
            15.0,
            10.0,
            shape,
            shape,
            voicing=data.voicing,
            frication=data.frication,
            fric_freq=data.fric_freq,
            fric_bandwidth=data.fric_bandwidth,
        )


def _stop_segments(phones: list[Phone], i: int, duration: float) -> Iterator[Segment]:
    """Yield closure, burst and aspiration for a stop or affricate."""
    data = PHONEMES[phones[i].name]
    following = phones[i + 1] if i + 1 < len(phones) else None
    shape = _locus(phones, i)
    scale = duration / max(1.0, data.duration)
    yield Segment(
        data.closure_ms * scale,
        20.0,
        3.0,
        shape,
        shape,
        voicing=0.18 if data.is_voiced else 0.0,
    )
    if Kind.AFFRICATE in data.kind:
        yield Segment(
            data.burst_ms * scale,
            20.0,
            4.0,
            shape,
            shape,
            voicing=data.voicing,
            frication=data.frication,
            fric_freq=data.fric_freq,
            fric_bandwidth=data.fric_bandwidth,
        )
        return
    released = following is not None and following.name != PAUSE
    yield Segment(
        data.burst_ms * scale * (1.0 if released else 0.7),
        20.0,
        1.0,
        shape,
        shape,
        voicing=0.3 if data.is_voiced else 0.0,
        frication=0.9 if released else 0.5,
        fric_freq=data.burst_freq,
        fric_bandwidth=1500.0,
    )
    if (
        data.aspiration_ms > 0
        and following is not None
        and (following.is_vowel or following.name in ("L", "R", "W", "Y"))
        and not (i > 0 and phones[i - 1].name == "S")
    ):
        target = _next_vowel_formants(phones, i)
        length = data.aspiration_ms * scale
        yield Segment(length, length * 0.8, 4.0, target, target, aspiration=0.5)


def _next_vowel_formants(phones: list[Phone], i: int) -> tuple[float, float, float]:
    for phone in phones[i + 1 : i + 4]:
        if phone.name == PAUSE:
            break
        data = PHONEMES[phone.name]
        if data.kind & (Kind.VOWEL | _APPROXIMANTS):
            return data.start
    return _NEUTRAL_FORMANTS


def _locus(phones: list[Phone], i: int) -> tuple[float, float, float]:
    """Return a consonant's formants pulled towards the neighbouring vowel."""
    name = phones[i].name
    f1, f2, f3 = PHONEMES[name].start
    if i + 1 < len(phones) and phones[i + 1].is_vowel:
        v1, v2, v3 = PHONEMES[phones[i + 1].name].start
    elif i > 0 and phones[i - 1].is_vowel:
        v1, v2, v3 = PHONEMES[phones[i - 1].name].end
    else:
        return f1, f2, f3
    if name in ("K", "G"):
        f2 = 2300.0 if v2 > 1600 else 1500.0
    return f1 + (v1 - f1) * 0.25, f2 + (v2 - f2) * 0.5, f3 + (v3 - f3) * 0.5
