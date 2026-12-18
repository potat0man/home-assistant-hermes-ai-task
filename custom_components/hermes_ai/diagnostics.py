"""Diagnostics for the Hermes AI Task integration."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant

if TYPE_CHECKING:
    from . import HermesConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: HermesConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry, without the API key."""
    return {
        "data": async_redact_data(dict(entry.data), {CONF_API_KEY}),
        "options": dict(entry.options),
        "advertised_models": entry.runtime_data,
    }
