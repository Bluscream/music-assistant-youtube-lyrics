"""
The YouTube Lyrics Metadata provider for Music Assistant.
Retrieves song transcripts/lyrics from YouTube/YouTube Music and formats them as LRC.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from music_assistant_models.enums import ProviderFeature

from .config import get_config_entries as get_config_entries
from .provider import YouTubeLyricsProvider

if TYPE_CHECKING:
    from music_assistant.mass import MusicAssistant
    from music_assistant.models import ProviderInstanceType
    from music_assistant_models.config_entries import ProviderConfig
    from music_assistant_models.provider import ProviderManifest

SUPPORTED_FEATURES = {
    ProviderFeature.TRACK_METADATA,
    ProviderFeature.LYRICS,
}


async def setup(
    mass: MusicAssistant, manifest: ProviderManifest, config: ProviderConfig
) -> ProviderInstanceType:
    """Initialize provider(instance) with given configuration."""
    return YouTubeLyricsProvider(mass, manifest, config, SUPPORTED_FEATURES)
