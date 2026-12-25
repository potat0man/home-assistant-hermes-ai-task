"""Config flow tests."""

from __future__ import annotations

from custom_components.hermes_ai.const import DOMAIN
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .conftest import KEY, MODELS, URL


async def test_user_flow(hass: HomeAssistant, aioclient_mock) -> None:
    """A working URL and key create an entry with the advertised model."""
    aioclient_mock.get(
        f"{URL}/models",
        json={"data": [{"id": "my-profile"}]},
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"url": f" {URL}/ ", "api_key": f"{KEY} "}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"url": URL, "api_key": KEY}
    assert result["options"]["model"] == "my-profile"
    assert result["result"].unique_id == URL
    assert aioclient_mock.mock_calls[-1][3]["Authorization"] == f"Bearer {KEY}"


async def test_user_flow_errors(hass: HomeAssistant, aioclient_mock) -> None:
    """Bad keys and unreachable servers show the right error, then recover."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    aioclient_mock.get(f"{URL}/models", status=401)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"url": URL, "api_key": "bad"}
    )
    assert result["errors"] == {"base": "invalid_auth"}

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/models", status=500)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"url": URL, "api_key": KEY}
    )
    assert result["errors"] == {"base": "cannot_connect"}

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/models", json=MODELS)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"url": URL, "api_key": KEY}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_abandoned_flow(hass: HomeAssistant, aioclient_mock) -> None:
    """Setup can start again after the page was reloaded in the middle of it."""
    aioclient_mock.get(f"{URL}/models", status=401)
    for _ in range(2):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"url": URL, "api_key": "bad"}
        )
        assert result["errors"] == {"base": "invalid_auth"}

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/models", json=MODELS)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"url": URL, "api_key": KEY}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert not hass.config_entries.flow.async_progress()


async def test_duplicate(hass: HomeAssistant, aioclient_mock, config_entry) -> None:
    """The same URL can't be added twice."""
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"url": URL, "api_key": KEY}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth(hass: HomeAssistant, aioclient_mock, config_entry) -> None:
    """Reauth stores the new key."""
    config_entry.add_to_hass(hass)
    aioclient_mock.get(f"{URL}/models", json=MODELS)
    result = await config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"api_key": "new"})
    assert result["reason"] == "reauth_successful"
    assert config_entry.data["api_key"] == "new"


async def test_reconfigure(hass: HomeAssistant, aioclient_mock, config_entry) -> None:
    """Reconfigure can move to another URL."""
    config_entry.add_to_hass(hass)
    new_url = "http://10.0.0.9:8642/v1"
    aioclient_mock.get(f"{new_url}/models", json=MODELS)
    aioclient_mock.get(f"{URL}/models", json=MODELS)
    result = await config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"url": new_url, "api_key": KEY}
    )
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data["url"] == new_url
    assert config_entry.unique_id == new_url


async def test_options(hass: HomeAssistant, aioclient_mock, config_entry) -> None:
    """Options set the model and timeout."""
    config_entry.add_to_hass(hass)
    aioclient_mock.get(f"{URL}/models", json=MODELS)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"model": "kitchen", "timeout": 60}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options == {"model": "kitchen", "timeout": 60}
