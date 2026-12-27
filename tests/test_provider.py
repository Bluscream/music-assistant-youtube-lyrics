"""Tests for the lookup order, the options and what is remembered."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from music_assistant.controllers.config.providers import ProviderConfigMixin
from music_assistant_models.errors import ResourceTemporarilyUnavailable, RetriesExhausted

from tests.conftest import track
from youtube_lyrics.config import CONFIG_ENTRIES

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from youtube_lyrics.provider import YouTubeLyricsProvider

LRC = "[00:01.00]One"


async def test_music_assistant_applies_saved_options(provider: YouTubeLyricsProvider) -> None:
    """2.11 asks the provider object for its options; those of a module function were dropped silently."""
    saved = {"instance_id": "youtube_lyrics", "values": {"enable_search": True, "languages": "de"}}

    class ConfigController(ProviderConfigMixin):
        def get(self, _key: str, _default: object = None) -> object:
            return {"type": "metadata", "domain": "youtube_lyrics", **saved}

    await ConfigController().rehydrate_provider_config(provider)
    assert provider.config.get_value("enable_search") is True
    assert provider.config.get_value("languages") == "de"
    assert {entry.key for entry in CONFIG_ENTRIES} <= provider.config.values.keys()


async def test_priority(provider: YouTubeLyricsProvider, config_values: dict[str, object]) -> None:
    others = 50
    assert provider.priority < others
    config_values["use_captions"] = True
    assert provider.priority > others


async def test_synced_lyrics_despite_plain_ones(provider: YouTubeLyricsProvider, client: MagicMock) -> None:
    client.music_lyrics.return_value = {"synced": LRC}
    result = await provider.get_track_metadata(track(lyrics="plain from elsewhere"))
    assert result is not None
    assert result.lrc_lyrics == LRC
    client.music_lyrics.assert_called_once_with("vid")


async def test_nothing_to_do_with_synced_lyrics(provider: YouTubeLyricsProvider, client: MagicMock) -> None:
    assert await provider.get_track_metadata(track(lrc=LRC)) is None
    client.music_lyrics.assert_not_called()


async def test_plain_lyrics_are_not_called_synced(provider: YouTubeLyricsProvider, client: MagicMock) -> None:
    client.music_lyrics.return_value = {"plain": "One"}
    result = await provider.get_track_metadata(track())
    assert result is not None
    assert (result.lyrics, result.lrc_lyrics) == ("One", None)
    assert await provider.get_track_metadata(track(lyrics="already")) is None


async def test_captions_are_off_by_default(provider: YouTubeLyricsProvider, client: MagicMock) -> None:
    assert await provider.get_track_metadata(track()) is None
    client.captions.assert_not_called()


@pytest.mark.parametrize(
    ("allowed", "plain", "expected"),
    [(False, None, False), (True, None, True), (True, "has lyrics", False)],
)
async def test_generated_captions_are_the_last_resort(  # noqa: PLR0913  two fixtures and one argument per column
    provider: YouTubeLyricsProvider,
    client: MagicMock,
    config_values: dict[str, object],
    *,
    allowed: bool,
    plain: str | None,
    expected: bool,
) -> None:
    config_values.update(use_captions=True, allow_generated=allowed, languages="en, de", translate_to="")
    client.captions.return_value = LRC
    result = await provider.get_track_metadata(track(lyrics=plain))
    assert result is not None
    assert result.lrc_lyrics == LRC
    client.captions.assert_called_once_with("vid", ["en", "de"], "", allow_generated=expected)


async def test_answers_are_remembered_but_failures_are_not(provider: YouTubeLyricsProvider, client: MagicMock) -> None:
    client.music_lyrics.side_effect = ResourceTemporarilyUnavailable("down")
    for _ in range(2):
        with pytest.raises(RetriesExhausted):
            await provider.get_track_metadata(track())
    assert client.music_lyrics.call_count == 2
    client.music_lyrics.side_effect = None
    for _ in range(3):
        assert await provider.get_track_metadata(track()) is None
    assert client.music_lyrics.call_count == 3


async def test_search(provider: YouTubeLyricsProvider, client: MagicMock, config_values: dict[str, object]) -> None:
    local = track(None, "filesystem_local", version="Live")
    assert await provider.get_track_metadata(local) is None
    client.search_songs.assert_not_called()

    config_values["enable_search"] = True
    good = SimpleNamespace(title="Song (Live)", artists=[{"name": "artist"}], duration_seconds=201, videoId="right")
    client.search_songs.return_value = [
        {**vars(good), "title": "Other", "videoId": "title"},
        {**vars(good), "artists": [{"name": "Cover Band"}], "videoId": "artist"},
        {**vars(good), "title": "Song", "videoId": "version"},
        {**vars(good), "duration_seconds": 230, "videoId": "length"},
        vars(good),
    ]
    client.music_lyrics.return_value = {"synced": LRC}
    assert await provider.get_track_metadata(local) is not None
    client.search_songs.assert_called_once_with("Artist Song Live")
    client.music_lyrics.assert_called_once_with("right")


async def test_a_part_of_a_video_is_not_looked_up(provider: YouTubeLyricsProvider, client: MagicMock) -> None:
    assert await provider.get_track_metadata(track("vid@15-222")) is None
    client.music_lyrics.assert_not_called()
