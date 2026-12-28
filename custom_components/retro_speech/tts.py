"""Text-to-speech entity for Retro Speech."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

from homeassistant.components.tts import (
    TextToSpeechEntity,
    TTSAudioRequest,
    TTSAudioResponse,
    Voice,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    CONF_PITCH,
    CONF_PRONUNCIATIONS,
    CONF_SPEED,
    CONF_VOICE,
    DEFAULT_VOICE,
    DOMAIN,
    MAX_MULTIPLIER,
    MIN_MULTIPLIER,
    VOICE_NAMES,
)
from .engine import SentenceSplitter, Speaker, parse_custom_words, wav_header

# The voices only speak English, whichever kind the assistant is set to.
LANGUAGES = ["en-GB", "en", "en-AU", "en-CA", "en-IE", "en-NZ", "en-US"]
OPTIONS = [CONF_VOICE, CONF_SPEED, CONF_PITCH]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the text-to-speech entity."""
    async_add_entities([RetroSpeechEntity(entry)])


class RetroSpeechEntity(TextToSpeechEntity):
    """Speaks in retro British character voices, synthesised locally."""

    _attr_name = "Retro Speech"  # the media source requires one
    _attr_default_language = "en-GB"
    _attr_supported_languages = LANGUAGES
    _attr_supported_options = OPTIONS

    def __init__(self, entry: ConfigEntry) -> None:
        """Initialize from the integration's settings."""
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Retro Speech",
            entry_type=DeviceEntryType.SERVICE,
        )
        self._attr_default_options = {
            CONF_VOICE: entry.options.get(CONF_VOICE, DEFAULT_VOICE),
            CONF_SPEED: entry.options.get(CONF_SPEED, 1.0),
            CONF_PITCH: entry.options.get(CONF_PITCH, 1.0),
        }
        self._custom_words = parse_custom_words(
            entry.options.get(CONF_PRONUNCIATIONS, "")
        )

    @callback
    def async_get_supported_voices(self, language: str) -> list[Voice] | None:
        """Return the voices, which are the same for every kind of English."""
        if language not in self.supported_languages:
            return None
        return [Voice(voice, name) for voice, name in VOICE_NAMES.items()]

    async def async_stream_tts_audio(
        self, request: TTSAudioRequest
    ) -> TTSAudioResponse:
        """Speak each sentence as soon as it has been written."""
        return TTSAudioResponse(
            "wav", self._audio(self._speaker(request.options), request.message_gen)
        )

    def _speaker(self, options: dict[str, Any]) -> Speaker:
        options = {**self._attr_default_options, **options}
        voice = str(options[CONF_VOICE]).lower()
        if voice not in VOICE_NAMES:
            raise HomeAssistantError(
                f"Unknown voice '{voice}'. Choose one of: {', '.join(VOICE_NAMES)}"
            )
        return Speaker(
            voice,
            speed=_multiplier(options, CONF_SPEED),
            pitch=_multiplier(options, CONF_PITCH),
            custom_words=self._custom_words,
        )

    async def _audio(
        self, speaker: Speaker, message_gen: AsyncGenerator[str]
    ) -> AsyncGenerator[bytes]:
        """Yield a WAV stream."""
        yield wav_header()
        splitter = SentenceSplitter()
        async for text in message_gen:
            for sentence in splitter.feed(text):
                async for pcm in self._speak(speaker, sentence):
                    yield pcm
        for sentence in splitter.flush():
            async for pcm in self._speak(speaker, sentence):
                yield pcm
        yield await self.hass.async_add_executor_job(speaker.finish)

    async def _speak(self, speaker: Speaker, text: str) -> AsyncGenerator[bytes]:
        """Render in the executor, a fraction of a second of audio at a time."""
        chunks = speaker.speak(text)
        while pcm := await self.hass.async_add_executor_job(next, chunks, None):
            yield pcm


def _multiplier(options: dict[str, Any], name: str) -> float:
    """Return a speed or pitch option as a number within limits."""
    try:
        value = float(options[name])
    except (TypeError, ValueError) as err:
        raise HomeAssistantError(f"{name} must be a number") from err
    if not MIN_MULTIPLIER <= value <= MAX_MULTIPLIER:
        raise HomeAssistantError(
            f"{name} must be between {MIN_MULTIPLIER} and {MAX_MULTIPLIER}"
        )
    return value
