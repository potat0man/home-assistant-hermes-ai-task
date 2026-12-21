"""Constants for the Hermes AI Task integration."""

from __future__ import annotations

import logging

DOMAIN = "hermes_ai"
LOGGER = logging.getLogger(__package__)

CONF_MODEL = "model"
CONF_TIMEOUT = "timeout"

DEFAULT_URL = "http://localhost:8642/v1"
DEFAULT_MODEL = "hermes-agent"
DEFAULT_TIMEOUT = 300
MIN_TIMEOUT = 10
MAX_TIMEOUT = 1800

# Time allowed for the quick /models check during setup and config flows.
CHECK_TIMEOUT = 15

# Hermes silently cuts every text part of a message to this many characters.
MAX_PART_LENGTH = 65_536
