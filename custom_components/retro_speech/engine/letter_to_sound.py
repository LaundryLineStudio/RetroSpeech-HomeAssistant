"""Letter-to-sound conversion: an exceptions dictionary, then context rules.

The rules follow Elovitz et al. (1976), rewritten for British vowels. They always
output the spelled R; the accent pass decides whether it is pronounced.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import gzip
from pathlib import Path
import re

from .phonemes import parse_phonemes
from .pronunciation_data import HOME_WORDS, RULES, WORDS

type Phones = tuple[tuple[str, bool], ...]

_CONSONANT = "[BCDFGHJKLMNPQRSTVWXZ]"
_SHARED = {
    "#": "[AEIOUY]+",
    ":": f"{_CONSONANT}*",
    "^": _CONSONANT,
    ".": "[BDGJLMNRVWZ]",
    "+": "[EIY]",
}
_RIGHT = _SHARED | {
    " ": r"(?:[^A-Z']|\Z)",
    "&": "[SCGZXJ]",
    "@": "[TSRDLZNJ]",
    "%": "(?:ING|ELY|ER|ES|ED|E)(?![A-Z'])",
}
# Left contexts are matched against the reversed text before the letter.
_LEFT = _SHARED | {
    " ": r"(?:[^A-Z']|\Z)",
    "&": "(?:H[CS]|[SCGZXJ])",
    "@": "(?:H[TCS]|[TSRDLZNJ])",
}


@dataclass(frozen=True, slots=True)
class _Rule:
    left: re.Pattern[str] | None
    match: re.Pattern[str]
    length: int
    phones: Phones


@dataclass(frozen=True, slots=True)
class Word:
    """Pronunciation of one word."""

    phones: Phones
    function: bool = False  # unstressed little words such as "the"


def _parse_rules(text: str) -> dict[str, list[_Rule]]:
    rules: dict[str, list[_Rule]] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        left, rest = line.split("[", 1)
        match, rest = rest.split("]", 1)
        right, phones = rest.split("=", 1)
        left_re = "".join(_LEFT.get(c, re.escape(c)) for c in reversed(left))
        right_re = "".join(_RIGHT.get(c, re.escape(c)) for c in right)
        rules.setdefault(match[0], []).append(
            _Rule(
                re.compile(left_re) if left else None,
                re.compile(re.escape(match) + right_re),
                len(match),
                parse_phonemes(phones),
            )
        )
    return rules


def _parse_words(text: str) -> dict[str, Word]:
    words: dict[str, Word] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        spelling, phones = line.split("=", 1)
        words[spelling.lstrip("~")] = Word(
            parse_phonemes(phones), spelling.startswith("~")
        )
    return words


_RULES = _parse_rules(RULES)
BASE_WORDS = _parse_words(WORDS)
_WORDS = BASE_WORDS | _parse_words(HOME_WORDS)
_VOICELESS = {"P", "T", "K", "F", "TH"}
_SIBILANTS = {"S", "Z", "SH", "ZH", "CH", "JH"}


def _load_lexicon() -> str:
    """Return a line of WORD=PHONEMES for each word the rules get wrong.

    Kept as one string because a dictionary this size would take tens of
    megabytes. Searching it takes well under a millisecond per new word.
    """
    path = Path(__file__).with_name("lexicon.txt.gz")
    return "\n" + gzip.decompress(path.read_bytes()).decode("ascii")


_LEXICON = _load_lexicon()


class Pronouncer:
    """Turns upper-case words into phonemes."""

    def __init__(
        self,
        custom: Mapping[str, Word] | None = None,
        *,
        words: Mapping[str, Word] = _WORDS,
        lexicon: str = _LEXICON,
    ) -> None:
        """Initialize with optional extra words that win over the built-in ones."""
        self._words = {**words, **(custom or {})}
        self._lexicon = lexicon
        self._cache: dict[str, Word] = {}

    def __call__(self, word: str) -> Word:
        """Return the pronunciation of an upper-case word."""
        if (known := self._words.get(word)) is not None:
            return known
        if (cached := self._cache.get(word)) is not None:
            return cached
        if word[-1:] == "S" and word[:-1] in self._words:
            result = self._plural(word)
        else:
            result = self._look_up(word) or self._plural(word)
        if result is None:
            result = Word(apply_rules(word))
        if len(self._cache) < 4096:
            self._cache[word] = result
        return result

    def _look_up(self, word: str) -> Word | None:
        """Find a word in the lexicon."""
        key = f"\n{word}="
        if (start := self._lexicon.find(key)) < 0:
            return None
        start += len(key)
        return Word(
            parse_phonemes(self._lexicon[start : self._lexicon.find("\n", start)])
        )

    def _plural(self, word: str) -> Word | None:
        """Handle "waters" and "water's" as "water" + Z."""
        if word.endswith("'S") and len(word) > 2:
            base = self(word[:-2])
        elif len(word) > 3 and word.endswith("S") and not word.endswith("SS"):
            base = self._words.get(word[:-1]) or self._look_up(word[:-1])
        else:
            return None
        if base is None or not base.phones:
            return None
        last = base.phones[-1][0]
        if last in _SIBILANTS:
            return Word((*base.phones, ("IH", False), ("Z", False)))
        return Word((*base.phones, ("S" if last in _VOICELESS else "Z", False)))


def apply_rules(word: str) -> Phones:
    """Pronounce an upper-case word from its spelling alone."""
    padded = f" {word} "
    size = len(padded)
    backwards = padded[::-1]
    phones: list[tuple[str, bool]] = []
    pos = 1
    while pos < size - 1:
        for rule in _RULES.get(padded[pos], ()):
            if rule.match.match(padded, pos) and (
                rule.left is None or rule.left.match(backwards, size - pos)
            ):
                phones.extend(rule.phones)
                pos += rule.length
                break
        else:
            pos += 1
    return tuple(phones)


def parse_custom_words(text: str) -> dict[str, Word]:
    """Parse the user's pronunciation list, one "word = pronunciation" per line.

    The pronunciation is either phonemes in capitals ("G R 'IH M Z B IY") or a
    plain respelling in lower case ("shivawn"). Raises ValueError with the
    offending line when a line can't be understood.
    """
    words: dict[str, Word] = {}
    plain = Pronouncer()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", "//")):
            continue
        spelling, separator, value = line.partition("=")
        spelling = spelling.strip().upper().replace("\u2019", "'")
        value = value.strip()
        if not separator or not value or not re.fullmatch(r"[A-Z']+", spelling):
            raise ValueError(line)
        if value == value.upper():
            try:
                words[spelling] = Word(parse_phonemes(value))
            except ValueError as err:
                raise ValueError(line) from err
            continue
        parts = re.findall(r"[A-Z']+", value.upper())
        phones = tuple(phone for part in parts for phone in plain(part).phones)
        if not phones:
            raise ValueError(line)
        words[spelling] = Word(phones)
    return words
