"""AI Task entity that sends tasks to Hermes Agent."""

from __future__ import annotations

import base64
import json
from pathlib import Path
import re
from typing import TYPE_CHECKING, Any

import aiohttp

from homeassistant.components import ai_task, conversation
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import llm
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import auth_headers
from .const import (
    CONF_MODEL,
    CONF_TIMEOUT,
    DEFAULT_MODEL,
    DEFAULT_TIMEOUT,
    DOMAIN,
    LOGGER,
    MAX_PART_LENGTH,
)

if TYPE_CHECKING:
    from . import HermesConfigEntry

try:  # Home Assistant 2026.9+ validates schemas with probatio.
    from probatio import to_openapi as _to_openapi

    def _schema_to_json(schema: Any, serializer: Any) -> dict[str, Any]:
        return _to_openapi(schema, custom_serializer=serializer, openapi_version="3.1.0")

except ImportError:  # Older releases ship voluptuous-openapi.
    from voluptuous_openapi import convert as _convert

    def _schema_to_json(schema: Any, serializer: Any) -> dict[str, Any]:
        return _convert(schema, custom_serializer=serializer)


ROLES: dict[type, str] = {
    conversation.SystemContent: "system",
    conversation.UserContent: "user",
    conversation.AssistantContent: "assistant",
}

JSON_INSTRUCTION = (
    "Reply with ONLY a JSON value, no prose and no code fences, matching this JSON schema: {schema}"
)

_FENCE = re.compile(r"^```[a-zA-Z0-9_-]*\s*\n?(.*?)\n?\s*```$", re.S)
_JSON_START = re.compile(r"[{\[]")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HermesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Hermes AI Task entity."""
    async_add_entities([HermesTaskEntity(entry)])


def _fits(value: Any, schema: dict[str, Any] | None) -> bool:
    """Return if a value looks like the object the schema asks for.

    This tells the answer apart from other JSON in the reply, such as a "[1]"
    citation or the inner object of an answer that was cut off.
    """
    if not schema or schema.get("type") != "object":
        return True
    if not isinstance(value, dict) or not value.keys() >= set(schema.get("required", [])):
        return False
    properties = schema.get("properties")
    return not value or not properties or not value.keys().isdisjoint(properties)


def parse_json(text: str, schema: dict[str, Any] | None = None) -> Any:
    """Return the first JSON value in a model reply that fits the schema.

    Accepts a bare JSON value, one wrapped in a Markdown code fence, or one
    surrounded by prose. Raises ValueError when there is none.
    """
    text = text.strip()
    if match := _FENCE.match(text):
        text = match.group(1).strip()
    try:
        value = json.loads(text)
    except ValueError:
        pass
    else:
        if _fits(value, schema):
            return value
        raise ValueError("JSON value does not fit the schema")
    decoder = json.JSONDecoder()
    index = 0
    while match := _JSON_START.search(text, index):
        try:
            value, index = decoder.raw_decode(text, match.start())
        except ValueError:
            index = match.start() + 1
            continue
        if _fits(value, schema):
            return value
    raise ValueError("no JSON value found")


def _image_part(attachment: conversation.Attachment) -> dict[str, Any]:
    """Return an OpenAI image_url content part for an attachment (blocking)."""
    if not attachment.mime_type.startswith("image/"):
        raise HomeAssistantError(
            f"Hermes only accepts image attachments, not {attachment.mime_type}"
        )
    data = base64.b64encode(Path(attachment.path).read_bytes()).decode()
    return {
        "type": "image_url",
        "image_url": {"url": f"data:{attachment.mime_type};base64,{data}"},
    }


def _text_parts(text: str) -> list[dict[str, Any]]:
    """Return text content parts, split at line breaks to stay under Hermes' cap.

    Hermes cuts longer parts without an error and joins text parts with a newline.
    """
    parts = []
    while len(text) > MAX_PART_LENGTH:
        cut = text.rfind("\n", 1, MAX_PART_LENGTH + 1)
        end, start = (cut, cut + 1) if cut > 0 else (MAX_PART_LENGTH, MAX_PART_LENGTH)
        parts.append({"type": "text", "text": text[:end]})
        text = text[start:]
    return [*parts, {"type": "text", "text": text}]


def build_messages(content: list[Any], json_schema: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Turn the chat log into OpenAI chat messages (blocking: reads attachments)."""
    messages: list[dict[str, Any]] = []
    for item in content:
        role = ROLES.get(type(item))
        if role is None or not item.content:
            continue
        if role != "user":
            messages.append({"role": role, "content": item.content})
            continue
        images = [_image_part(att) for att in getattr(item, "attachments", None) or []]
        messages.append({"role": role, "content": [*_text_parts(item.content), *images]})

    if json_schema is not None:
        # A part of its own, so long instructions can't push it past Hermes' cap.
        note = _text_parts(JSON_INSTRUCTION.format(schema=json.dumps(json_schema)))
        if not messages or messages[-1]["role"] != "user":
            messages.append({"role": "user", "content": []})
        parts = messages[-1]["content"]
        index = sum(part["type"] == "text" for part in parts)
        parts[index:index] = note

    for message in messages:  # Plain text needs no parts.
        if isinstance(message["content"], list) and len(message["content"]) == 1:
            message["content"] = message["content"][0]["text"]
    return messages


def _error_text(body: str) -> str:
    """Return the message of an OpenAI-style error body, or the body itself."""
    try:
        return str(json.loads(body)["error"]["message"])[:200]
    except (KeyError, TypeError, ValueError):
        return body[:200]


def _reply_text(payload: Any) -> str:
    """Return the assistant text from a chat completion response.

    Hermes answers HTTP 200 for a failed run that produced any text, for example
    a provider error, and tells it apart only by finish_reason.
    """
    try:
        choice = payload["choices"][0]
        content = choice["message"]["content"]
    except (KeyError, IndexError, TypeError) as err:
        raise HomeAssistantError(f"Unexpected reply from Hermes: {str(payload)[:200]}") from err
    if isinstance(content, list):  # Content parts instead of a plain string.
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    content = content or ""

    details = payload.get("hermes") or {}
    reason = choice.get("finish_reason")
    if reason in ("error", "cancelled"):
        cause = str(details.get("error") or content or reason)[:200]
        raise HomeAssistantError(f"Hermes did not finish the task: {cause}")
    if not content.strip():
        raise HomeAssistantError("Hermes sent an empty reply")
    if reason == "length":
        LOGGER.warning(
            "Hermes stopped early (%s), its reply may be incomplete",
            details.get("error_code") or reason,
        )
    return content


class HermesTaskEntity(ai_task.AITaskEntity):
    """Hermes Agent AI Task entity."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_supported_features = (
        ai_task.AITaskEntityFeature.GENERATE_DATA | ai_task.AITaskEntityFeature.SUPPORT_ATTACHMENTS
    )

    def __init__(self, entry: HermesConfigEntry) -> None:
        """Initialize the entity."""
        self._entry = entry
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Nous Research",
            model=entry.options.get(CONF_MODEL, DEFAULT_MODEL),
            entry_type=DeviceEntryType.SERVICE,
        )

    async def _async_generate_data(
        self,
        task: ai_task.GenDataTask,
        chat_log: conversation.ChatLog,
    ) -> ai_task.GenDataTaskResult:
        """Send the task to Hermes and return its answer."""
        json_schema = None
        if task.structure:
            llm_api = getattr(task, "llm_api", None)
            serializer = llm_api.custom_serializer if llm_api else llm.selector_serializer
            json_schema = _schema_to_json(task.structure, serializer)

        messages = await self.hass.async_add_executor_job(
            build_messages, list(chat_log.content), json_schema
        )
        text = await self._async_complete(messages)

        chat_log.async_add_assistant_content_without_tools(
            conversation.AssistantContent(agent_id=self.entity_id, content=text)
        )
        if not task.structure:
            return ai_task.GenDataTaskResult(conversation_id=chat_log.conversation_id, data=text)
        try:
            data = parse_json(text, json_schema)
        except ValueError as err:
            raise HomeAssistantError(
                f"Hermes returned no JSON matching the structure: {text[:200]}"
            ) from err
        return ai_task.GenDataTaskResult(conversation_id=chat_log.conversation_id, data=data)

    async def _async_complete(self, messages: list[dict[str, Any]]) -> str:
        """Call POST /chat/completions and return the reply text."""
        data = self._entry.data
        options = self._entry.options
        timeout = options.get(CONF_TIMEOUT, DEFAULT_TIMEOUT)
        try:
            async with async_get_clientsession(self.hass).post(
                f"{data[CONF_URL]}/chat/completions",
                headers=auth_headers(data[CONF_API_KEY]),
                json={
                    "model": options.get(CONF_MODEL, DEFAULT_MODEL),
                    "messages": messages,
                },
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp:
                if resp.status in (401, 403):
                    self._entry.async_start_reauth(self.hass)
                    raise HomeAssistantError("Hermes rejected the API key")
                if resp.status == 413:
                    raise HomeAssistantError(
                        "The task is too large for Hermes, send fewer or smaller images"
                    )
                if resp.status == 429:
                    raise HomeAssistantError(
                        "Hermes is busy (too many concurrent runs), try again later"
                    )
                if resp.status != 200:
                    raise HomeAssistantError(
                        f"Hermes API error {resp.status}: {_error_text(await resp.text())}"
                    )
                payload = await resp.json(content_type=None)
        except TimeoutError as err:
            raise HomeAssistantError(f"Hermes did not answer within {timeout} seconds") from err
        except aiohttp.ClientError as err:
            raise HomeAssistantError(f"Can't reach Hermes: {err}") from err
        except ValueError as err:
            raise HomeAssistantError("Hermes sent a reply that is not JSON") from err
        return _reply_text(payload)
