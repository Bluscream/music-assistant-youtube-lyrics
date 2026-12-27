"""Shared fixtures: the provider on a mocked Music Assistant with a working in-memory cache."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock

import pytest
from music_assistant.helpers.throttle_retry import ThrottlerManager
from music_assistant_models.media_items import Artist, MediaItemMetadata, ProviderMapping, Track
from music_assistant_models.unique_list import UniqueList

from youtube_lyrics import SUPPORTED_FEATURES
from youtube_lyrics.client import YouTubeClient
from youtube_lyrics.provider import YouTubeLyricsProvider

if TYPE_CHECKING:
    from collections.abc import Mapping


def track(  # noqa: PLR0913  test builder: every field is an optional override
    video_id: str | None = "vid",
    domain: str = "ytmusic_free",
    *,
    name: str = "Song",
    version: str = "",
    duration: int = 200,
    lyrics: str | None = None,
    lrc: str | None = None,
) -> Track:
    """Build a track, by default one that comes from YouTube Music."""
    mapping = ProviderMapping(item_id=video_id or "file.mp3", provider_domain=domain, provider_instance=domain)
    return Track(
        item_id="1",
        provider="library",
        name=name,
        version=version,
        duration=duration,
        artists=UniqueList([Artist(item_id="a", provider="library", name="Artist", provider_mappings=set())]),
        provider_mappings={mapping},
        metadata=MediaItemMetadata(lyrics=lyrics, lrc_lyrics=lrc),
    )


class FakeConfig:
    """Provider config stand-in reading from a dict."""

    def __init__(self, values: Mapping[str, object]) -> None:
        """Store the values."""
        self.values = values
        self.instance_id = "youtube_lyrics"
        self.name = "YouTube Lyrics"

    def get_value(self, key: str, default: object = None) -> object:
        """Return a value or the default."""
        return self.values.get(key, default)


@pytest.fixture
def config_values() -> dict[str, object]:
    """Config values of the provider; tests mutate it."""
    return {}


@pytest.fixture
def client() -> MagicMock:
    """A YouTube client that finds nothing."""
    mocked = MagicMock(spec=YouTubeClient)
    mocked.music_lyrics.return_value = {}
    mocked.captions.return_value = None
    mocked.search_songs.return_value = []
    return mocked


@pytest.fixture
async def provider(config_values: dict[str, object], client: MagicMock) -> YouTubeLyricsProvider:
    """The provider, with its client replaced."""
    mass = MagicMock()
    stored: dict[str, object] = {}

    async def read(key: str, **_kwargs: object) -> tuple[object, bool, bool]:
        return stored.get(key), key in stored, key in stored

    async def write(key: str, data: object, **_kwargs: object) -> None:
        stored[key] = data

    mass.cache.get_with_freshness = AsyncMock(side_effect=read)
    mass.cache.set = AsyncMock(side_effect=write)
    mass.create_task.side_effect = lambda coro, **_kwargs: asyncio.ensure_future(coro)
    manifest = MagicMock(domain="youtube_lyrics")
    instance = YouTubeLyricsProvider(mass, manifest, FakeConfig(config_values), SUPPORTED_FEATURES)  # type: ignore[arg-type]  # FakeConfig duck-types ProviderConfig
    await instance.handle_async_init()
    instance.client = client
    instance.throttler = ThrottlerManager(rate_limit=1000, retry_attempts=1)
    return instance
