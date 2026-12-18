"""Hermes Agent as a Home Assistant AI Task entity."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_KEY, CONF_URL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import CannotConnect, InvalidAuth, async_list_models

PLATFORMS = [Platform.AI_TASK]

type HermesConfigEntry = ConfigEntry[list[str]]


async def async_setup_entry(hass: HomeAssistant, entry: HermesConfigEntry) -> bool:
    """Set up Hermes from a config entry."""
    try:
        models = await async_list_models(
            async_get_clientsession(hass), entry.data[CONF_URL], entry.data[CONF_API_KEY]
        )
    except InvalidAuth as err:
        raise ConfigEntryAuthFailed("Hermes rejected the API key") from err
    except CannotConnect as err:
        raise ConfigEntryNotReady(f"Can't reach Hermes: {err}") from err

    entry.runtime_data = models
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HermesConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
