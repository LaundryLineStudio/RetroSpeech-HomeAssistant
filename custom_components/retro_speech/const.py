"""Constants for Retro Speech."""

from typing import Final

DOMAIN: Final = "retro_speech"

CONF_VOICE: Final = "voice"
CONF_SPEED: Final = "speed"
CONF_PITCH: Final = "pitch"
CONF_PRONUNCIATIONS: Final = "pronunciations"

DEFAULT_VOICE: Final = "butler"
MIN_MULTIPLIER: Final = 0.5
MAX_MULTIPLIER: Final = 2.0

VOICE_NAMES: Final = {
    "butler": "Butler (posh, deep)",
    "duchess": "Duchess (posh, fluttery)",
    "vicar": "Vicar (gentle, sing-song)",
    "urchin": "Urchin (Cockney)",
    "captain": "Captain (West Country sea dog)",
    "crone": "Crone (old hedge witch)",
    "highlander": "Highlander (Scottish)",
    "millworker": "Mill worker (Yorkshire)",
    "bard": "Bard (Welsh)",
    "rogue": "Rogue (Irish)",
    "troll": "Troll (huge and slow)",
    "sprite": "Sprite (tiny and quick)",
    "ghost": "Ghost (whispering)",
    "automaton": "Automaton (clockwork monotone)",
}
