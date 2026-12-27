"""YouTube Lyrics metadata provider."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any, override

from music_assistant.controllers.cache import use_cache
from music_assistant.helpers.throttle_retry import ThrottlerManager, throttle_with_retries
from music_assistant.models.metadata_provider import MetadataProvider
from music_assistant_models.media_items import MediaItemMetadata

from .client import YouTubeClient
from .config import (
    CONF_ALLOW_GENERATED,
    CONF_ENABLE_SEARCH,
    CONF_LANGUAGES,
    CONF_TRANSLATE_TO,
    CONF_USE_CAPTIONS,
    CONFIG_ENTRIES,
)
from .matching import mapped_video_id, matching_video_id

if TYPE_CHECKING:
    from music_assistant_models.config_entries import ConfigEntry
    from music_assistant_models.media_items import Track

CACHE_SECONDS = 14 * 24 * 3600

# Lower is asked first; Music Assistant's own lyrics providers have 50.
PRIORITY_LICENSED_LYRICS = 40
PRIORITY_WITH_CAPTIONS = 90


class YouTubeLyricsProvider(MetadataProvider):
    """Lyrics from YouTube Music, and optionally from video captions."""

    client: YouTubeClient
    throttler: ThrottlerManager

    @property
    @override
    def priority(self) -> int:
        """Ask this provider first for licensed lyrics, but last when it may answer with captions."""
        return PRIORITY_WITH_CAPTIONS if self._flag(CONF_USE_CAPTIONS) else PRIORITY_LICENSED_LYRICS

    @override
    async def get_config_entries(self) -> tuple[ConfigEntry, ...]:
        """Return the options of this provider."""
        return CONFIG_ENTRIES

    @override
    async def handle_async_init(self) -> None:
        """Handle async initialization of the provider."""
        self.client = YouTubeClient()
        # A background scan tries once: Music Assistant comes back to the track later.
        self.throttler = ThrottlerManager(rate_limit=2, period=1, retry_attempts=2, low_priority_retry_attempts=1)

    @override
    async def get_track_metadata(self, track: Track) -> MediaItemMetadata | None:
        """Retrieve lyrics for a track, synced ones if there are any."""
        # Plain lyrics from another provider must not stop the search for synced ones.
        if track.metadata.lrc_lyrics:
            return None
        video_id = mapped_video_id(track) or await self._search_video_id(track)
        if not video_id:
            self.logger.debug("No YouTube video for %s", track.name)
            return None

        lyrics = await self._music_lyrics(video_id)
        synced, plain = lyrics.get("synced"), lyrics.get("plain")
        if not synced and self._flag(CONF_USE_CAPTIONS):
            has_lyrics = bool(plain or track.metadata.lyrics)
            synced = await self._captions(
                video_id,
                self._text(CONF_LANGUAGES),
                self._text(CONF_TRANSLATE_TO),
                self._flag(CONF_ALLOW_GENERATED) and not has_lyrics,
            )
        if not synced and (not plain or track.metadata.lyrics):
            return None
        self.logger.debug("Found %s lyrics for %s", "synced" if synced else "plain", track.name)
        return MediaItemMetadata(lyrics=plain, lrc_lyrics=synced)

    async def _search_video_id(self, track: Track) -> str | None:
        if not self._flag(CONF_ENABLE_SEARCH) or not track.artists or not track.name:
            return None
        query = " ".join(part for part in (track.artists[0].name, track.name, track.version) if part)
        return matching_video_id(await self._search(query), track)

    @use_cache(CACHE_SECONDS)
    @throttle_with_retries
    async def _search(self, query: str) -> list[dict[str, Any]]:
        results = await asyncio.to_thread(self.client.search_songs, query)
        return [{key: r.get(key) for key in ("videoId", "title", "artists", "duration_seconds")} for r in results]

    @use_cache(CACHE_SECONDS)
    @throttle_with_retries
    async def _music_lyrics(self, video_id: str) -> dict[str, str]:
        return await asyncio.to_thread(self.client.music_lyrics, video_id)

    @use_cache(CACHE_SECONDS)
    @throttle_with_retries
    async def _captions(
        self,
        video_id: str,
        languages: str,
        translate_to: str,
        allow_generated: bool,  # noqa: FBT001  positional so that it is part of the cache key
    ) -> str | None:
        codes = [code.strip() for code in languages.split(",") if code.strip()]
        return await asyncio.to_thread(
            self.client.captions, video_id, codes, translate_to, allow_generated=allow_generated
        )

    def _flag(self, key: str) -> bool:
        return bool(self.config.get_value(key, default=False))

    def _text(self, key: str) -> str:
        return str(self.config.get_value(key, default="") or "").strip()
