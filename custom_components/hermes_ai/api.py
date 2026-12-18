"""Small client for the Hermes Agent OpenAI-compatible API server."""

from __future__ import annotations

from typing import Any

import aiohttp

from .const import CHECK_TIMEOUT


class HermesError(Exception):
    """Base error talking to Hermes."""


class CannotConnect(HermesError):
    """Hermes could not be reached or answered with an error."""


class InvalidAuth(HermesError):
    """Hermes rejected the API key."""


def normalize_url(url: str) -> str:
    """Return the base URL without surrounding spaces or a trailing slash."""
    return url.strip().rstrip("/")


def auth_headers(api_key: str) -> dict[str, str]:
    """Return the request headers for the given API key."""
    return {"Authorization": f"Bearer {api_key}"}


async def async_list_models(session: aiohttp.ClientSession, url: str, api_key: str) -> list[str]:
    """Return the model ids that Hermes advertises on GET /models.

    This doubles as a connection and API key check.
    """
    try:
        async with session.get(
            f"{url}/models",
            headers=auth_headers(api_key),
            timeout=aiohttp.ClientTimeout(total=CHECK_TIMEOUT),
        ) as resp:
            if resp.status in (401, 403):
                raise InvalidAuth
            if resp.status != 200:
                raise CannotConnect(f"HTTP {resp.status}")
            payload: Any = await resp.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise CannotConnect(str(err) or type(err).__name__) from err

    models: list[str] = []
    if isinstance(payload, dict) and isinstance(payload.get("data"), list):
        models = [
            str(item["id"]) for item in payload["data"] if isinstance(item, dict) and item.get("id")
        ]
    return models
