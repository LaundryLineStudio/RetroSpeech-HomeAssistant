"""Retro formant speech engine. Has no Home Assistant or third-party dependencies."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
import struct

from .compiler import SpeechCompiler
from .letter_to_sound import Pronouncer, Word, parse_custom_words
from .normalise import SentenceSplitter, normalise
from .synth import OUTPUT_RATE, FormantSynth
from .voices import VOICES

__all__ = [
    "OUTPUT_RATE",
    "VOICES",
    "SentenceSplitter",
    "Speaker",
    "parse_custom_words",
    "wav_header",
]


class Speaker:
    """Speaks sentences in one continuous stream of 16-bit mono PCM."""

    def __init__(
        self,
        voice: str,
        *,
        pitch: float = 1.0,
        speed: float = 1.0,
        custom_words: Mapping[str, Word] | None = None,
    ) -> None:
        """Initialize with a voice name and optional multipliers."""
        voices = {name: preset.scaled(pitch, speed) for name, preset in VOICES.items()}
        self._compiler = SpeechCompiler(voices[voice], voices, Pronouncer(custom_words))
        self._synth = FormantSynth()

    def speak(self, text: str) -> Iterator[bytes]:
        """Yield PCM for some text."""
        for utterance in self._compiler.compile(normalise(text)):
            yield from self._synth.render(utterance)

    def finish(self) -> bytes:
        """Return the end of the last sound."""
        return self._synth.tail(self._compiler.voice)

    def transcribe(self, text: str) -> str:
        """Return the phonemes for some text, for debugging pronunciation."""
        return self._compiler.transcribe(normalise(text))


def wav_header(data_size: int = 0) -> bytes:
    """Return a WAV header. A size of 0 means a stream of unknown length."""
    return struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_size,
        b"WAVE",
        b"fmt ",
        16,
        1,  # PCM
        1,  # mono
        OUTPUT_RATE,
        OUTPUT_RATE * 2,
        2,
        16,
        b"data",
        data_size,
    )
