"""Configuration schema for YouTube Lyrics."""

from __future__ import annotations

from typing import TYPE_CHECKING

from music_assistant_models.config_entries import ConfigEntry
from music_assistant_models.enums import ConfigEntryType

if TYPE_CHECKING:
    from music_assistant_models.config_entries import ConfigValueType
    from music_assistant.mass import MusicAssistant

CONF_ENABLE_SEARCH = "enable_search"
CONF_LANGUAGES = "languages"
CONF_ALLOW_GENERATED = "allow_generated"
CONF_TRANSLATE_TO = "translate_to"


async def get_config_entries(
    mass: MusicAssistant,
    instance_id: str | None = None,
    action: str | None = None,
    values: dict[str, ConfigValueType] | None = None,
) -> tuple[ConfigEntry, ...]:
    """Return Config entries to setup this provider."""
    # ruff: noqa: ARG001
    return (
        ConfigEntry(
            key=CONF_ENABLE_SEARCH,
            type=ConfigEntryType.BOOLEAN,
            label="Search YouTube for video ID",
            description="If enabled, search YouTube Music when a track does not have a YouTube/YTMusic provider mapping.",
            default_value=False,
            required=True,
        ),
        ConfigEntry(
            key=CONF_LANGUAGES,
            type=ConfigEntryType.STRING,
            label="Preferred Languages",
            description="Comma-separated language codes in priority order (e.g., 'en,es,de').",
            default_value="en",
            required=True,
        ),
        ConfigEntry(
            key=CONF_ALLOW_GENERATED,
            type=ConfigEntryType.BOOLEAN,
            label="Allow Auto-Generated Transcripts",
            description="Allow retrieving auto-generated transcripts if manual ones are not available.",
            default_value=True,
            required=True,
        ),
        ConfigEntry(
            key=CONF_TRANSLATE_TO,
            type=ConfigEntryType.STRING,
            label="Translate To Language Code",
            description="Optional target language code to translate the transcript to (e.g. 'es', 'fr'). Leave blank to disable translation.",
            default_value="",
            required=False,
        ),
    )
