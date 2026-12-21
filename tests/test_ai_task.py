"""AI Task entity tests."""

from __future__ import annotations

from pathlib import Path

import pytest
import voluptuous as vol

from custom_components.hermes_ai.ai_task import build_messages, parse_json
from homeassistant.components import ai_task, conversation
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import selector

from .conftest import MODELS, URL

ENTITY = "ai_task.hermes"


def _reply(text, finish_reason="stop", **extra):
    message = {"role": "assistant", "content": text}
    return {"choices": [{"message": message, "finish_reason": finish_reason}], **extra}


async def _setup(hass, aioclient_mock, config_entry):
    config_entry.add_to_hass(hass)
    aioclient_mock.get(f"{URL}/models", json=MODELS)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()


async def test_generate_text(hass: HomeAssistant, aioclient_mock, config_entry) -> None:
    """A plain task returns Hermes' text."""
    await _setup(hass, aioclient_mock, config_entry)
    assert hass.states.get(ENTITY) is not None
    aioclient_mock.post(f"{URL}/chat/completions", json=_reply("All quiet."))

    result = await ai_task.async_generate_data(
        hass, task_name="t", entity_id=ENTITY, instructions="Summarize"
    )
    assert result.data == "All quiet."
    body = aioclient_mock.mock_calls[-1][2]
    assert body["model"] == "hermes-agent"
    assert body["messages"][-1] == {"role": "user", "content": "Summarize"}


async def test_generate_structured(hass: HomeAssistant, aioclient_mock, config_entry) -> None:
    """Structured tasks get a schema hint and parse fenced, chatty JSON."""
    await _setup(hass, aioclient_mock, config_entry)
    aioclient_mock.post(
        f"{URL}/chat/completions",
        json=_reply('Sure!\n```json\n{"count": 3, "note": "a } b"}\n```'),
    )
    result = await ai_task.async_generate_data(
        hass,
        task_name="t",
        entity_id=ENTITY,
        instructions="Count",
        structure=vol.Schema(
            {
                vol.Required("count"): selector.NumberSelector(),
                vol.Optional("note"): selector.TextSelector(),
            }
        ),
    )
    assert result.data == {"count": 3, "note": "a } b"}
    parts = aioclient_mock.mock_calls[-1][2]["messages"][-1]["content"]
    assert parts[0] == {"type": "text", "text": "Count"}
    assert "JSON schema" in parts[1]["text"] and '"count"' in parts[1]["text"]


async def test_structured_missing_field(hass: HomeAssistant, aioclient_mock, config_entry) -> None:
    """A reply without a required field fails instead of returning partial data."""
    await _setup(hass, aioclient_mock, config_entry)
    aioclient_mock.post(f"{URL}/chat/completions", json=_reply('{"note": "x"}'))
    with pytest.raises(HomeAssistantError, match="no JSON matching"):
        await ai_task.async_generate_data(
            hass,
            task_name="t",
            entity_id=ENTITY,
            instructions="Count",
            structure=vol.Schema(
                {
                    vol.Required("count"): selector.NumberSelector(),
                    vol.Optional("note"): selector.TextSelector(),
                }
            ),
        )


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        (
            _reply("API call failed", "error", hermes={"error": "provider down"}),
            "did not finish the task: provider down",
        ),
        (_reply("Stopping here", "cancelled"), "did not finish the task: Stopping here"),
        (_reply(""), "empty reply"),
        (_reply(None), "empty reply"),
    ],
)
async def test_failed_run(
    hass: HomeAssistant, aioclient_mock, config_entry, reply, message
) -> None:
    """Hermes reports failed runs with HTTP 200; they must not look like answers."""
    await _setup(hass, aioclient_mock, config_entry)
    aioclient_mock.post(f"{URL}/chat/completions", json=reply)
    with pytest.raises(HomeAssistantError, match=message):
        await ai_task.async_generate_data(hass, task_name="t", entity_id=ENTITY, instructions="x")


async def test_early_stop(hass: HomeAssistant, aioclient_mock, config_entry, caplog) -> None:
    """A run that hit a limit still returns its text, with a warning."""
    await _setup(hass, aioclient_mock, config_entry)
    aioclient_mock.post(
        f"{URL}/chat/completions",
        json=_reply("So far so good", "length", hermes={"error_code": "output_truncated"}),
    )
    result = await ai_task.async_generate_data(
        hass, task_name="t", entity_id=ENTITY, instructions="x"
    )
    assert result.data == "So far so good"
    assert "output_truncated" in caplog.text


@pytest.mark.parametrize(
    ("status", "message"),
    [
        (401, "rejected the API key"),
        (413, "too large"),
        (429, "busy"),
        (500, "API error 500: nope$"),
    ],
)
@pytest.mark.parametrize("body", ["nope", '{"error": {"message": "nope", "code": "x"}}'])
async def test_errors(
    hass: HomeAssistant, aioclient_mock, config_entry, status, message, body
) -> None:
    """HTTP errors become readable Home Assistant errors."""
    await _setup(hass, aioclient_mock, config_entry)
    aioclient_mock.post(f"{URL}/chat/completions", status=status, text=body)
    with pytest.raises(HomeAssistantError, match=message):
        await ai_task.async_generate_data(hass, task_name="t", entity_id=ENTITY, instructions="x")


async def test_setup_retry_and_auth(hass: HomeAssistant, aioclient_mock, config_entry) -> None:
    """Setup retries when Hermes is down and asks for a key when rejected."""
    config_entry.add_to_hass(hass)
    aioclient_mock.get(f"{URL}/models", status=502)
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/models", status=401)
    await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    assert any(
        flow["context"]["source"] == "reauth" for flow in hass.config_entries.flow.async_progress()
    )


def test_parse_json() -> None:
    """JSON is found in many reply shapes."""
    assert parse_json('{"a": 1}') == {"a": 1}
    assert parse_json("```\n[1, 2]\n```") == [1, 2]
    assert parse_json('Here: {"a": [1]} done {"b": 2}') == {"a": [1]}
    assert parse_json("x {not json} then [3]") == [3]
    with pytest.raises(ValueError):
        parse_json("no json here")


def test_parse_json_schema() -> None:
    """With a schema, only an object that fits it is accepted."""
    schema = {"type": "object", "properties": {"a": {}, "b": {}}, "required": ["a"]}
    assert parse_json('As noted in [1], {"a": 1}', schema) == {"a": 1}
    assert parse_json('Tool said {"ok": true}. Answer: {"a": 1}', schema) == {"a": 1}
    for bad in ('{"b": 1}', "[1]", '[{"a": 1}]', '{"a": {"b": 1}, "b": '):
        with pytest.raises(ValueError):
            parse_json(bad, schema)

    optional = {"type": "object", "properties": {"a": {}}, "required": []}
    assert parse_json("{}", optional) == {}
    with pytest.raises(ValueError):
        parse_json('{"a": {"x": 1}, "b": ', optional)


def test_build_messages_long_text() -> None:
    """Long instructions are split so Hermes' 65,536 character cap drops nothing."""
    text = "\n".join(f"line {i}" for i in range(20_000))
    messages = build_messages([conversation.UserContent(content=text)], {"type": "object"})
    *chunks, note = (part["text"] for part in messages[0]["content"])
    assert all(len(chunk) <= 65_536 for chunk in chunks)
    assert "\n".join(chunks) == text
    assert "JSON schema" in note


def test_build_messages_attachments(tmp_path: Path) -> None:
    """Image attachments become data URLs; others are refused."""
    image = tmp_path / "a.png"
    image.write_bytes(b"png")
    content = [
        conversation.SystemContent(content="sys"),
        conversation.UserContent(
            content="What is this?",
            attachments=[
                conversation.Attachment(
                    media_content_id="media-source://x", mime_type="image/png", path=image
                )
            ],
        ),
    ]
    messages = build_messages(content, {"type": "object"})
    assert messages[0] == {"role": "system", "content": "sys"}
    parts = messages[1]["content"]
    assert parts[0]["text"] == "What is this?"
    assert "JSON schema" in parts[1]["text"]
    assert parts[2]["image_url"]["url"] == "data:image/png;base64,cG5n"

    content[1] = conversation.UserContent(
        content="Read",
        attachments=[
            conversation.Attachment(
                media_content_id="media-source://y", mime_type="application/pdf", path=image
            )
        ],
    )
    with pytest.raises(HomeAssistantError, match="image"):
        build_messages(content, None)
