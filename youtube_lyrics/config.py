"""Configuration schema for YouTube Lyrics."""

from __future__ import annotations

from music_assistant_models.config_entries import ConfigEntry
from music_assistant_models.enums import ConfigEntryType

CONF_ENABLE_SEARCH = "enable_search"
CONF_USE_CAPTIONS = "use_captions"
CONF_ALLOW_GENERATED = "allow_generated"
CONF_LANGUAGES = "languages"
CONF_TRANSLATE_TO = "translate_to"

CONFIG_ENTRIES = (
    ConfigEntry(
        key=CONF_ENABLE_SEARCH,
        type=ConfigEntryType.BOOLEAN,
        label="Search YouTube Music for other tracks",
        description="Also look up tracks that do not come from YouTube. Only a result with the same title, artist, version and length is used.",
        default_value=False,
        required=False,
    ),
    ConfigEntry(
        key=CONF_USE_CAPTIONS,
        type=ConfigEntryType.BOOLEAN,
        label="Use video captions",
        description="When YouTube Music has no timed lyrics, use the captions somebody wrote for the video. This provider is then asked after all other lyrics providers, so that captions stay a last resort.",
        default_value=False,
        required=False,
    ),
    ConfigEntry(
        key=CONF_ALLOW_GENERATED,
        type=ConfigEntryType.BOOLEAN,
        label="Allow auto-generated captions",
        description="Also use captions made by speech recognition, but only for tracks without any other lyrics. They are often wrong. Needs 'Use video captions'.",
        default_value=False,
        required=False,
    ),
    ConfigEntry(
        key=CONF_LANGUAGES,
        type=ConfigEntryType.STRING,
        label="Preferred caption languages",
        description="Comma-separated language codes in priority order (e.g. 'en,es,de'). 'en' includes variants such as 'en-GB'.",
        default_value="en",
        required=False,
    ),
    ConfigEntry(
        key=CONF_TRANSLATE_TO,
        type=ConfigEntryType.STRING,
        label="Translate captions to",
        description="Optional language code to machine-translate captions to (e.g. 'es'). Leave blank for the original text.",
        default_value="",
        required=False,
    ),
)
