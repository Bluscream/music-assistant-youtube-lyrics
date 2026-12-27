"""Tests for the YouTube calls, with the libraries underneath replaced."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, cast
from unittest.mock import MagicMock

import pytest
import requests
from music_assistant_models.errors import RateLimited, ResourceTemporarilyUnavailable
from youtube_transcript_api import IpBlocked, TranscriptsDisabled

from youtube_lyrics import client as client_module
from youtube_lyrics.client import TimeoutSession, YouTubeClient, captions_to_lrc, pick_transcript

if TYPE_CHECKING:
    from youtube_transcript_api import FetchedTranscript, Transcript


def transcript(code: str, *, generated: bool = False) -> Transcript:
    """Build the parts of a transcript that matter for picking one."""
    fake = MagicMock(language_code=code, is_generated=generated, is_translatable=True)
    fake.translation_languages = [SimpleNamespace(language_code="es")]
    fake.fetch.return_value = snippets(*[(float(i), f"line {i}") for i in range(6)])
    fake.translate.return_value.fetch.return_value = snippets(*[(float(i), f"es {i}") for i in range(6)])
    return cast("Transcript", fake)


def snippets(*parts: tuple[float, str]) -> FetchedTranscript:
    """Build fetched captions from (seconds, text) pairs."""
    return cast("FetchedTranscript", [SimpleNamespace(start=start, text=text) for start, text in parts])


@pytest.fixture
def ytmusic(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """The ytmusicapi client."""
    mocked = MagicMock()
    monkeypatch.setattr("youtube_lyrics.client.ytmusicapi.YTMusic", MagicMock(return_value=mocked))
    return mocked


@pytest.fixture
def listing(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """The ``list`` call of the captions library."""
    api = MagicMock()
    monkeypatch.setattr(client_module, "YouTubeTranscriptApi", MagicMock(return_value=api))
    return cast("MagicMock", api.list)


def test_timed_lyrics(ytmusic: MagicMock) -> None:
    ytmusic.get_watch_playlist.return_value = {"lyrics": "MPLYx"}
    ytmusic.get_lyrics.return_value = {
        "hasTimestamps": True,
        "lyrics": [SimpleNamespace(text="One", start_time=59996), SimpleNamespace(text="", start_time=61000)],
    }
    assert YouTubeClient().music_lyrics("vid") == {"synced": "[00:59.99]One\n[01:01.00]"}
    ytmusic.get_lyrics.assert_called_once_with("MPLYx", timestamps=True)


def test_plain_and_missing_lyrics(ytmusic: MagicMock) -> None:
    ytmusic.get_watch_playlist.return_value = {"lyrics": "MPLYx"}
    ytmusic.get_lyrics.return_value = {"hasTimestamps": False, "lyrics": "One\nTwo"}
    assert YouTubeClient().music_lyrics("vid") == {"plain": "One\nTwo"}
    ytmusic.get_watch_playlist.return_value = {"lyrics": None}
    assert YouTubeClient().music_lyrics("vid") == {}


@pytest.mark.parametrize("error", [requests.ConnectionError("no route"), KeyError("contents")])
def test_music_failures_are_temporary(ytmusic: MagicMock, error: Exception) -> None:
    ytmusic.get_watch_playlist.side_effect = error
    ytmusic.search.side_effect = error
    with pytest.raises(ResourceTemporarilyUnavailable):
        YouTubeClient().music_lyrics("vid")
    with pytest.raises(ResourceTemporarilyUnavailable):
        YouTubeClient().search_songs("query")


def test_captions(listing: MagicMock) -> None:
    listing.return_value = [transcript("en")]
    found = YouTubeClient().captions("vid", ["en"], "", allow_generated=False)
    assert found is not None
    assert found.startswith("[00:00.00]line 0\n[00:01.00]line 1")
    translated = YouTubeClient().captions("vid", ["en"], "es", allow_generated=False)
    assert translated is not None
    assert "es 0" in translated
    assert YouTubeClient().captions("vid", ["en"], "xx", allow_generated=False) == found
    listing.return_value = [transcript("en", generated=True)]
    assert YouTubeClient().captions("vid", ["en"], "", allow_generated=False) is None


def test_no_captions_is_an_answer_but_a_block_is_not(listing: MagicMock) -> None:
    listing.side_effect = TranscriptsDisabled("vid")
    assert YouTubeClient().captions("vid", ["en"], "", allow_generated=True) is None
    listing.side_effect = IpBlocked("vid")
    with pytest.raises(RateLimited) as blocked:
        YouTubeClient().captions("vid", ["en"], "", allow_generated=True)
    assert blocked.value.backoff_time == client_module.BLOCKED_BACKOFF
    listing.side_effect = requests.Timeout()
    with pytest.raises(ResourceTemporarilyUnavailable):
        YouTubeClient().captions("vid", ["en"], "", allow_generated=True)


@pytest.mark.parametrize(
    ("written", "generated", "languages", "allow", "expected"),
    [
        (["de", "en-GB"], ["en"], ["en"], True, "en-GB"),
        (["en-GB", "en"], [], ["en"], False, "en"),
        (["de"], ["de"], ["en"], True, "de"),
        (["de", "fr"], [], ["en"], True, None),
        ([], ["en"], ["en"], False, None),
        ([], ["ja"], ["en"], True, "ja"),
        ([], [], ["en"], True, None),
    ],
)
def test_pick_transcript(
    written: list[str], generated: list[str], languages: list[str], *, allow: bool, expected: str | None
) -> None:
    available = [*map(transcript, written), *(transcript(code, generated=True) for code in generated)]
    picked = pick_transcript(available, languages, allow_generated=allow)
    assert (picked.language_code if picked else None) == expected


def test_caption_cleaning() -> None:
    lines = [
        (0.0, "[Music]"),
        (1.0, "♪ One\ntwo ♪"),
        (2.0, "[♪♪♪]"),
        (3.0, "(Oh) yeah"),
        (4.0, "a"),
        (5.0, "b"),
        (6.0, "c"),
    ]
    assert (
        captions_to_lrc(snippets(*lines))
        == "[00:01.00]One two\n[00:03.00](Oh) yeah\n[00:04.00]a\n[00:05.00]b\n[00:06.00]c"
    )
    assert captions_to_lrc(snippets(*lines[:4])) is None


def test_requests_have_a_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    send = MagicMock()
    monkeypatch.setattr(requests.Session, "request", send)
    TimeoutSession().request("GET", "https://example.test")
    TimeoutSession().request("GET", "https://example.test", timeout=3)
    assert [call.kwargs["timeout"] for call in send.call_args_list] == [client_module.REQUEST_TIMEOUT, 3]
