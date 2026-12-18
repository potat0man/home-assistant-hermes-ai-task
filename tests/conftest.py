"""Fixtures for Hermes AI Task tests."""

from __future__ import annotations

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hermes_ai.const import CONF_MODEL, CONF_TIMEOUT, DOMAIN
from homeassistant.setup import async_setup_component

URL = "http://hermes.local:8642/v1"
KEY = "secret"
MODELS = {"object": "list", "data": [{"id": "hermes-agent", "object": "model"}]}


@pytest.fixture(autouse=True)
async def auto_enable_custom_integrations(hass, enable_custom_integrations):
    """Enable custom integrations and the core integration in every test."""
    assert await async_setup_component(hass, "homeassistant", {})


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """Return a Hermes config entry."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Hermes",
        unique_id=URL,
        data={"url": URL, "api_key": KEY},
        options={CONF_MODEL: "hermes-agent", CONF_TIMEOUT: 300},
    )
