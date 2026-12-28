"""Config and options flow for Retro Speech."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
)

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
from .engine import parse_custom_words

_MULTIPLIER = NumberSelector(
    NumberSelectorConfig(
        min=MIN_MULTIPLIER,
        max=MAX_MULTIPLIER,
        step=0.05,
        mode=NumberSelectorMode.SLIDER,
    )
)

SETTINGS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_VOICE, default=DEFAULT_VOICE): SelectSelector(
            SelectSelectorConfig(
                options=[
                    SelectOptionDict(value=voice, label=name)
                    for voice, name in VOICE_NAMES.items()
                ],
                mode=SelectSelectorMode.DROPDOWN,
            )
        ),
        vol.Required(CONF_SPEED, default=1.0): _MULTIPLIER,
        vol.Required(CONF_PITCH, default=1.0): _MULTIPLIER,
        vol.Optional(CONF_PRONUNCIATIONS): TextSelector(
            TextSelectorConfig(multiline=True)
        ),
    }
)


def _validate(user_input: dict[str, Any]) -> tuple[dict[str, str], dict[str, str]]:
    """Return form errors and their placeholders."""
    try:
        parse_custom_words(user_input.get(CONF_PRONUNCIATIONS, ""))
    except ValueError as err:
        return {CONF_PRONUNCIATIONS: "bad_pronunciation"}, {"line": str(err)}
    return {}, {"line": ""}


class RetroSpeechConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle adding Retro Speech."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> RetroSpeechOptionsFlow:
        """Return the options flow."""
        return RetroSpeechOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the default voice."""
        errors: dict[str, str] = {}
        placeholders = {"line": ""}
        if user_input is not None:
            errors, placeholders = _validate(user_input)
            if not errors:
                return self.async_create_entry(
                    title="Retro Speech", data={}, options=user_input
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                SETTINGS_SCHEMA, user_input
            ),
            errors=errors,
            description_placeholders=placeholders,
        )


class RetroSpeechOptionsFlow(OptionsFlowWithReload):
    """Handle changing the settings."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the same settings as when adding the integration."""
        errors: dict[str, str] = {}
        placeholders = {"line": ""}
        if user_input is not None:
            errors, placeholders = _validate(user_input)
            if not errors:
                return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                SETTINGS_SCHEMA, user_input or self.config_entry.options
            ),
            errors=errors,
            description_placeholders=placeholders,
        )
