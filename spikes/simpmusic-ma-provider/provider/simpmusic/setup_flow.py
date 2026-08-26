"""Interactive setup for the SimpMusic bridge provider."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from music_assistant.constants import CONF_ENTRY_UNOFFICIAL_PROVIDER
from music_assistant.models.setup_flow import SetupFlowError
from music_assistant_models.config_entries import ConfigEntry
from music_assistant_models.enums import ConfigEntryType

from .constants import (
    CONF_API_TOKEN,
    CONF_BRIDGE_URL,
    CONF_CACHE_ENABLED,
    CONF_CACHE_ROOT,
    CONF_DOWNLOAD_CONCURRENCY,
    CONF_MINIMUM_FREE_SPACE_MB,
    CONF_REMOTE_FALLBACK,
    DEFAULT_BRIDGE_URL,
    DEFAULT_CACHE_ENABLED,
    DEFAULT_CACHE_ROOT,
    DEFAULT_DOWNLOAD_CONCURRENCY,
    DEFAULT_MINIMUM_FREE_SPACE_MB,
    DEFAULT_REMOTE_FALLBACK,
)

if TYPE_CHECKING:
    from music_assistant.models.setup_flow import SetupSession


_ENTRIES = (
    CONF_ENTRY_UNOFFICIAL_PROVIDER,
    ConfigEntry(
        key=CONF_BRIDGE_URL,
        type=ConfigEntryType.STRING,
        required=True,
        default_value=DEFAULT_BRIDGE_URL,
    ),
    ConfigEntry(
        key=CONF_API_TOKEN,
        type=ConfigEntryType.SECURE_STRING,
        required=False,
    ),
    ConfigEntry(
        key=CONF_CACHE_ENABLED,
        type=ConfigEntryType.BOOLEAN,
        default_value=DEFAULT_CACHE_ENABLED,
    ),
    ConfigEntry(
        key=CONF_CACHE_ROOT,
        type=ConfigEntryType.STRING,
        default_value=DEFAULT_CACHE_ROOT,
    ),
    ConfigEntry(
        key=CONF_DOWNLOAD_CONCURRENCY,
        type=ConfigEntryType.INTEGER,
        default_value=DEFAULT_DOWNLOAD_CONCURRENCY,
        range=(1, 8),
    ),
    ConfigEntry(
        key=CONF_MINIMUM_FREE_SPACE_MB,
        type=ConfigEntryType.INTEGER,
        default_value=DEFAULT_MINIMUM_FREE_SPACE_MB,
        range=(0, 1_048_576),
    ),
    ConfigEntry(
        key=CONF_REMOTE_FALLBACK,
        type=ConfigEntryType.BOOLEAN,
        default_value=DEFAULT_REMOTE_FALLBACK,
    ),
)


async def run_setup(session: SetupSession) -> None:
    """Collect bridge connection details and create the provider."""
    errors: dict[str, str] | None = None
    setup_data = dict(session.context.setup_data)
    while True:
        entries = [
            replace(entry, value=setup_data.get(entry.key, entry.value))
            for entry in _ENTRIES
        ]
        submitted = await session.form(
            entries, step_id="user", errors=errors, last_step=True
        )
        setup_data.update(submitted)
        try:
            await session.finish(setup_data)
            return
        except SetupFlowError as err:
            errors = {"base": err.translation_key or str(err)}
