"""Turns written assistant replies into words the synth can say.

Handles what Home Assistant and language models tend to send: Markdown, times,
dates, decimals, units, currency, abbreviations and emoji. Inline voice tags pass
through untouched.
"""

from __future__ import annotations

import re
import unicodedata

from .compiler import TAG_RE, number_words

_LETTERS = {
    "A": "'EY",
    "B": "B 'IY",
    "C": "S 'IY",
    "D": "D 'IY",
    "E": "'IY",
    "F": "'EH F",
    "G": "JH 'IY",
    "H": "'EY CH",
    "I": "'AY",
    "J": "JH 'EY",
    "K": "K 'EY",
    "L": "'EH L",
    "M": "'EH M",
    "N": "'EH N",
    "O": "'OW",
    "P": "P 'IY",
    "Q": "K Y 'UW",
    "R": "'AA R",
    "S": "'EH S",
    "T": "T 'IY",
    "U": "Y 'UW",
    "V": "V 'IY",
    "W": "D 'AH B AX LL Y UW",
    "X": "'EH K S",
    "Y": "W 'AY",
    "Z": "Z 'EH D",
}

# Spelled out letter by letter. Other capitals are too when they have no vowel.
_SPELLED = set(
    [
        "AC",
        "AI",
        "AM",
        "API",
        "AQI",
        "BBC",
        "CEO",
        "CPU",
        "DIY",
        "EU",
        "ETA",
        "EV",
        "FAQ",
        "GPU",
        "HA",
        "IP",
        "IR",
        "ISS",
        "LED",
        "LEDS",
        "NHS",
        "OS",
        "PC",
        "PCS",
        "PM",
        "QR",
        "TV",
        "TVS",
        "UI",
        "UK",
        "UPS",
        "URL",
        "US",
        "USA",
        "USB",
        "UV",
    ]
)
_SPELLED_LOWER = {"tv", "tvs", "ip", "usb", "pc", "mqtt", "hvac", "url", "api", "vs"}

_COMPASS = {"N": "north", "S": "south", "E": "east", "W": "west"}

_MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
_MONTH_RE = "|".join([*_MONTHS, *(f"{m[:3]}\\b\\.?" for m in _MONTHS), r"Sept\b\.?"])

_ORDINALS = {
    "ONE": "first",
    "TWO": "second",
    "THREE": "third",
    "FIVE": "fifth",
    "EIGHT": "eighth",
    "NINE": "ninth",
    "TWELVE": "twelfth",
}

# unit: (singular, plural)
_UNITS = {
    "%": ("percent", "percent"),
    "\u00b0C": ("degree Celsius", "degrees Celsius"),
    "\u00b0F": ("degree Fahrenheit", "degrees Fahrenheit"),
    "\u00b0": ("degree", "degrees"),
    "km/h": ("kilometre per hour", "kilometres per hour"),
    "kph": ("kilometre per hour", "kilometres per hour"),
    "mph": ("mile per hour", "miles per hour"),
    "m/s": ("metre per second", "metres per second"),
    "kWh": ("kilowatt hour", "kilowatt hours"),
    "Wh": ("watt hour", "watt hours"),
    "MW": ("megawatt", "megawatts"),
    "kW": ("kilowatt", "kilowatts"),
    "W": ("watt", "watts"),
    "V": ("volt", "volts"),
    "mA": ("milliamp", "milliamps"),
    "GHz": ("gigahertz", "gigahertz"),
    "MHz": ("megahertz", "megahertz"),
    "kHz": ("kilohertz", "kilohertz"),
    "Hz": ("hertz", "hertz"),
    "lx": ("lux", "lux"),
    "hPa": ("hectopascal", "hectopascals"),
    "kPa": ("kilopascal", "kilopascals"),
    "mbar": ("millibar", "millibars"),
    "psi": ("pound per square inch", "pounds per square inch"),
    "\u00b5g/m3": ("microgram per cubic metre", "micrograms per cubic metre"),
    "mg/m3": ("milligram per cubic metre", "milligrams per cubic metre"),
    "m3": ("cubic metre", "cubic metres"),
    "m2": ("square metre", "square metres"),
    "ppm": ("part per million", "parts per million"),
    "ppb": ("part per billion", "parts per billion"),
    "dBm": ("decibel milliwatt", "decibel milliwatts"),
    "dB": ("decibel", "decibels"),
    "mm": ("millimetre", "millimetres"),
    "cm": ("centimetre", "centimetres"),
    "km": ("kilometre", "kilometres"),
    "m": ("metre", "metres"),
    "ft": ("foot", "feet"),
    "kg": ("kilogram", "kilograms"),
    "mg": ("milligram", "milligrams"),
    "g": ("gram", "grams"),
    "lbs": ("pound", "pounds"),
    "lb": ("pound", "pounds"),
    "oz": ("ounce", "ounces"),
    "ml": ("millilitre", "millilitres"),
    "mL": ("millilitre", "millilitres"),
    "L": ("litre", "litres"),
    "TB": ("terabyte", "terabytes"),
    "GB": ("gigabyte", "gigabytes"),
    "MB": ("megabyte", "megabytes"),
    "KB": ("kilobyte", "kilobytes"),
    "kB": ("kilobyte", "kilobytes"),
    "Gbps": ("gigabit per second", "gigabits per second"),
    "Mbps": ("megabit per second", "megabits per second"),
    "hrs": ("hour", "hours"),
    "hr": ("hour", "hours"),
    "h": ("hour", "hours"),
    "mins": ("minute", "minutes"),
    "min": ("minute", "minutes"),
    "secs": ("second", "seconds"),
    "sec": ("second", "seconds"),
    "ms": ("millisecond", "milliseconds"),
    "s": ("second", "seconds"),
}
_UNIT_RE = "|".join(sorted(map(re.escape, _UNITS), key=len, reverse=True))

_CURRENCY = {
    "\u00a3": ("pound", "pounds", "p"),
    "$": ("dollar", "dollars", "cents"),
    "\u20ac": ("euro", "euros", "cents"),
}

_NUMBER = r"[0-9]+(?:\.[0-9]+)?"
# Not the tail of a longer word or number, such as the 3 in "MP3" or "1.2.3".
_BEFORE = r"(?<![\w.])"

_ABBREVIATIONS = (
    (re.compile(r"\be\.g\.,?", re.I), "for example,"),
    (re.compile(r"\bi\.e\.,?", re.I), "that is,"),
    (re.compile(r"\betc\b\.?(?=\s+[A-Z])"), "et cetera."),
    (re.compile(r"\betc\b\.?", re.I), "et cetera"),
    (re.compile(r"\bvs\b\.?", re.I), "versus"),
    (re.compile(r"\bapprox\b\.?", re.I), "approximately"),
    (re.compile(r"\bwi-?fi\b", re.I), "wifi"),
    (re.compile(r"\be-?mail", re.I), "email"),
    (re.compile(r"\bCO[2\u2082]\b"), "C O 2"),
    (re.compile(r"\bPM\s?2\.5\b"), "P M 2.5"),
)

_MARKDOWN = (
    (re.compile(r"```.*?```", re.S), " "),
    (re.compile(r"!?\[([^\]]*)\]\([^)]*\)"), r"\1"),
    (re.compile(r"https?://\S+|\bwww\.\S+"), "a web link"),
    (re.compile(r"^\s*(?:[-*\u2022+]|#{1,6}|>)\s+", re.M), ""),
    (re.compile(r"^\s*(?:[-*_]\s*){3,}$", re.M), ""),
    (re.compile(r"[*`~#|]+(?=\D|$)|[*`~|]"), " "),
)

_PUNCTUATION = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2212": "-",
        "\u2011": "-",
        "\u00ba": "\u00b0",
        "\u03bc": "\u00b5",
        "\u2103": "\u00b0C",
        "\u2109": "\u00b0F",
        "\u00b2": "2",
        "\u00b3": "3",
        "\u00a0": " ",
        "\u202f": " ",
        "\t": " ",
        "\r": None,
    }
)

_SYMBOLS = {
    "&": " and ",
    "@": " at ",
    "+": " plus ",
    "=": " equals ",
    "\u00d7": " times ",
    "\u00f7": " divided by ",
    "\u2192": ", ",
    "/": " ",
    "_": " ",
    "[": " ",
    "]": " ",
    "%": " percent ",
    "\u00b0": " degrees ",
}


def normalise(text: str) -> str:
    """Return text with everything but the inline tags written as words."""
    result = []
    position = 0
    text = _strip_markdown(text)
    for tag in TAG_RE.finditer(text):
        result += [_words(text[position : tag.start()]), tag[0]]
        position = tag.end()
    result.append(_words(text[position:]))
    return "".join(result)


def _strip_markdown(text: str) -> str:
    text = text.translate(_PUNCTUATION)
    for pattern, replacement in _MARKDOWN:
        text = pattern.sub(replacement, text)
    # Lines without punctuation (lists, titles) still need a breath between them.
    text = re.sub(r"(?<=[^\s.,!?;:])[ ]*\n\s*\n+", ". ", text)
    return re.sub(r"(?<=[^\s.,!?;:])[ ]*\n\s*(?=\S)", ", ", text)


def _words(text: str) -> str:
    for pattern, replacement in _ABBREVIATIONS:
        text = pattern.sub(replacement, text)
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
    text = _dates(text)
    text = _times(text)
    text = _numbers(text)
    for symbol, spoken in _SYMBOLS.items():
        text = text.replace(symbol, spoken)
    return re.sub(r"[A-Za-z][A-Za-z']*", _spell, _plain_letters(text))


def _plain_letters(text: str) -> str:
    """Drop accents, emoji and anything else that can't be spoken."""
    if text.isascii():
        return text
    text = unicodedata.normalize("NFKD", text.replace("\u00df", "ss"))
    return "".join(
        c if c.isascii() or c in "\u2014\u2026" else "-" if c == "\u2013" else ""
        for c in text
    )


# ------------------------------------------------------------------------ dates


def _ordinal(number: int) -> str:
    words = number_words(number)
    last = words[-1]
    if last in _ORDINALS:
        words[-1] = _ORDINALS[last]
    elif last.endswith("Y"):
        words[-1] = last[:-1] + "ieth"
    else:
        words[-1] = last + "th"
    return " ".join(words).lower()


def _year(number: int) -> str:
    century, rest = divmod(number, 100)
    if number < 1100 or number > 2099 or number % 1000 < 10:
        return " ".join(number_words(number)).lower()
    if rest == 0:
        return " ".join([*number_words(century), "hundred"]).lower()
    tail = number_words(rest)
    if rest < 10:
        tail.insert(0, "oh")
    return " ".join([*number_words(century), *tail]).lower()


def _month(name: str) -> str:
    return next(m for m in _MONTHS if m[:3].lower() == name[:3].lower())


def _dates(text: str) -> str:
    def spoken(day: str, month: str, year: str | None, us_order: bool = False) -> str:
        ordinal = _ordinal(int(day))
        date = f"{month} the {ordinal}" if us_order else f"the {ordinal} of {month}"
        return f"{date}, {_year(int(year))}" if year else date

    def iso(match: re.Match[str]) -> str:
        month, day = int(match[2]), int(match[3])
        if not (1 <= month <= 12 and 1 <= day <= 31):
            return match[0]
        date = spoken(match[3], _MONTHS[month - 1], match[1])
        return f"{date}, " if match[0].endswith("T") else date

    text = re.sub(r"\b(\d{4})-(\d{2})-(\d{2})(?:T(?=\d))?", iso, text)
    text = re.sub(
        rf"\b({_MONTH_RE})\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?![:.]\d)(?:,?\s+(\d{{4}})\b)?",
        lambda m: spoken(m[2], _month(m[1]), m[3], us_order=True),
        text,
    )
    text = re.sub(
        rf"\b(?:the\s+)?(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTH_RE})(?!\w)(?:,?\s+(\d{{4}})\b)?",
        lambda m: spoken(m[1], _month(m[2]), m[3]),
        text,
    )
    text = re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", lambda m: _ordinal(int(m[1][:9])), text)
    return re.sub(
        r"\b((?:in|since|from|until|by|of|year)\s+)((?:19|20)\d\d)\b(?![.%\u00b0]\S)(?!\s*(?:"
        + _UNIT_RE
        + r")(?!\w))",
        lambda m: m[1] + _year(int(m[2])),
        text,
        flags=re.IGNORECASE,
    )


# ------------------------------------------------------------------------ times


def _times(text: str) -> str:
    def clock(match: re.Match[str]) -> str:
        hour, minute = int(match[1]), int(match[2])
        if hour > 24 or minute > 59:
            return match[0]
        half = (match[3] or "").lower()
        words = number_words(hour)
        if minute:
            words += (["OH"] if minute < 10 else []) + number_words(minute)
        elif half:
            pass
        elif 1 <= hour <= 12:
            words.append("O'CLOCK")
        else:
            words.append("HUNDRED")
        return " ".join(words).lower() + (f" {half[0].upper()}M" if half else "")

    half = r"(?:\s?([ap])(?:m\b|\.m\.(?!\s+[A-Z])|\.m(?=\.)))"
    text = re.sub(
        rf"{_BEFORE}(\d{{1,2}}):(\d{{2}})(?::\d{{2}}(?:\.\d+)?)?(?!\d|:\d){half}?",
        clock,
        text,
        flags=re.IGNORECASE,
    )
    return re.sub(
        rf"{_BEFORE}(\d{{1,2}}){half}",
        lambda m: f"{m[1]} {m[2].upper()}M",
        text,
        flags=re.IGNORECASE,
    )


# ---------------------------------------------------------------------- numbers


def _spoken_number(text: str) -> str:
    whole, _, decimals = text.partition(".")
    if len(whole) > 12 or (len(whole) > 1 and whole[0] == "0"):
        spoken = " ".join(" ".join(number_words(int(d))) for d in whole)
    else:
        spoken = " ".join(number_words(int(whole)))
    if decimals.strip("0"):
        digits = " ".join(number_words(int(d))[0] for d in decimals.rstrip("0"))
        spoken += f" point {digits}"
    return spoken.lower()


def _numbers(text: str) -> str:
    def money(match: re.Match[str]) -> str:
        one, many, cents = _CURRENCY[match[1]]
        whole, _, part = match[2].partition(".")
        if match[3]:
            return f"{_spoken_number(match[2])} {match[3]} {many}"
        amount = f"{_spoken_number(whole)} {one if int(whole) == 1 else many}"
        if len(part) != 2 or part == "00":
            return (
                amount if part in ("", "00") else f"{_spoken_number(match[2])} {many}"
            )
        if whole == "0":
            pennies = "pence" if cents == "p" else cents
            return f"{_spoken_number(str(int(part)))} {pennies}"
        return f"{amount} {_spoken_number(str(int(part)))}"

    def unit(match: re.Match[str]) -> str:
        name = _UNITS[match[2].replace(" ", "")]
        return f"{match[1]} {name[float(match[1]) != 1]}"

    text = re.sub(
        rf"([\u00a3$\u20ac])\s?({_NUMBER})(?:\s?(million|billion|thousand)\b)?",
        money,
        text,
    )
    # In "1h 20m" and "5m 30s" the m is minutes, not metres.
    text = re.sub(r"(?<=\dh)\s?(\d+)\s?m\b", r" \1 min", text)
    text = re.sub(r"\b(\d+)m\s?(?=\d+\s?s\b)", r"\1 min ", text)
    # Ranges first, so that the dash isn't read as a minus sign.
    text = re.sub(rf"(?<=\d)\s?[-\u2013]\s?(?={_NUMBER})", " to ", text)
    text = re.sub(rf"(?<!\w)-\s?(?={_NUMBER})", "minus ", text)
    text = re.sub(r"\u00b0\s+(?=[CF]\b)", "\u00b0", text)
    text = re.sub(rf"(?<![\w.])({_NUMBER})\s?({_UNIT_RE})(?!\w)", unit, text)
    text = re.sub(
        rf"\b(per\s|/)({_UNIT_RE})(?!\w)", lambda m: f"per {_UNITS[m[2]][0]}", text
    )
    text = re.sub(r"#\s?(?=\d)", "number ", text)
    text = re.sub(
        r"(?<![\w/])(\d{1,2})/(\d{1,2})(?![\w/])",
        lambda m: "a half" if m[0] == "1/2" else f"{m[1]} out of {m[2]}",
        text,
    )
    # Version numbers and addresses: every dot is a "point".
    text = re.sub(
        r"\d+(?:\.\d+){2,}",
        lambda m: " point ".join(_spoken_number(p) for p in m[0].split(".")),
        text,
    )
    return re.sub(_NUMBER, lambda m: f" {_spoken_number(m[0])} ", text)


def _spell(match: re.Match[str]) -> str:
    word = match[0]
    if len(word) == 1:
        if word in ("a", "A", "I"):
            # "A" is only the article when another word follows it.
            follow = match.string[match.end() : match.end() + 2]
            if word != "A" or re.fullmatch(r" [A-Za-z]", follow):
                return word
        return _letters(word)
    plural = word[-1:] == "s" and word[:-1].isupper() and len(word) > 2
    core = word[:-1] if plural else word
    if re.fullmatch("[NS]{1,2}[EW]|[EW][NS][EW]", word):
        return " ".join(_COMPASS[point] for point in word)
    if not core.isalpha():
        return word
    spelled = (
        core in _SPELLED
        or word in _SPELLED_LOWER
        or (core.isupper() and len(core) <= 6 and not re.search("[AEIOUY]", core))
    )
    if not spelled:
        return word
    return _letters(core.upper()) + ("[ph:Z]" if plural else "")


def _letters(word: str) -> str:
    return " ".join(f"[ph:{_LETTERS[letter]}]" for letter in word.upper())


# -------------------------------------------------------------------- streaming

_ENDING_RE = re.compile(r"[.!?\u2026]+[\"')\]*_\u201d\u2019]*\s+|\n+(?=\S)")
_NOT_ENDING_RE = re.compile(
    r"(?:\b(?:Mr|Mrs|Ms|Dr|St|approx|vs|etc|e\.g|i\.e|[ap]\.m)|(?:^|\n)\s*\d{1,2})\.\s+$",
    re.IGNORECASE,
)


class SentenceSplitter:
    """Collects streamed text and hands it back one complete sentence at a time."""

    def __init__(self) -> None:
        """Initialize an empty buffer."""
        self._buffer = ""

    def feed(self, text: str) -> list[str]:
        """Add text and return the sentences that are now complete."""
        self._buffer += text
        sentences = []
        start = 0
        in_code = False
        for match in _ENDING_RE.finditer(self._buffer):
            in_code = self._buffer.count("```", start, match.end()) % 2 == 1
            if in_code or _NOT_ENDING_RE.search(self._buffer[start : match.end()]):
                continue
            sentences.append(self._buffer[start : match.end()])
            start = match.end()
        self._buffer = self._buffer[start:]
        return [sentence for sentence in sentences if sentence.strip()]

    def flush(self) -> list[str]:
        """Return whatever is left."""
        rest, self._buffer = self._buffer, ""
        return [rest] if rest.strip() else []
