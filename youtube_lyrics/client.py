"""Blocking calls to YouTube Music and YouTube captions; run them in a thread."""

from __future__ import annotations

import re
import threading
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, override

import requests
import ytmusicapi
from music_assistant.helpers.lyrics import convert_to_lrc_lyrics
from music_assistant_models.errors import RateLimited, ResourceTemporarilyUnavailable
from youtube_transcript_api import (
    AgeRestricted,
    InvalidVideoId,
    NoTranscriptFound,
    RequestBlocked,
    TranscriptsDisabled,
    VideoUnavailable,
    VideoUnplayable,
    YouTubeTranscriptApi,
    YouTubeTranscriptApiException,
)
from ytmusicapi.exceptions import YTMusicError

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from youtube_transcript_api import FetchedTranscript, Transcript

REQUEST_TIMEOUT = 10
# Seconds without requests after YouTube blocked this address; asking on would prolong the block.
BLOCKED_BACKOFF = 3600
# Fewer lines than this are a title card or a sound description, not lyrics.
MIN_CAPTION_LINES = 5

_NOTES = re.compile(r"[♩♪♫♬]+")
_SOUND_TAG = re.compile(r"^\s*(?:[\[(][^\])]*[\])]\s*)+$")
_NO_CAPTIONS = (
    AgeRestricted,
    InvalidVideoId,
    NoTranscriptFound,
    TranscriptsDisabled,
    VideoUnavailable,
    VideoUnplayable,
)


class TimeoutSession(requests.Session):
    """A requests session that never waits forever."""

    @override
    def request(self, *args: Any, **kwargs: Any) -> requests.Response:
        """Send a request, with a timeout unless the caller set one."""
        if kwargs.get("timeout") is None:
            kwargs["timeout"] = REQUEST_TIMEOUT
        return super().request(*args, **kwargs)


@contextmanager
def _failures_are_temporary(what: str) -> Iterator[None]:
    """Report any failed request as temporary, so that it is not remembered as "no lyrics"."""
    try:
        yield
    except (
        YTMusicError,
        YouTubeTranscriptApiException,
        requests.RequestException,
        # ytmusicapi raises these when YouTube Music changes its answers.
        KeyError,
        IndexError,
        TypeError,
    ) as err:
        detail = (str(err).strip().splitlines() or [""])[0]
        msg = f"{what} failed: {detail or type(err).__name__}"
        raise ResourceTemporarilyUnavailable(msg) from err


class YouTubeClient:
    """YouTube Music's lyrics and search, and YouTube's captions.

    Every method raises ResourceTemporarilyUnavailable when it could not get an answer, which is
    different from an answer without lyrics.
    """

    def __init__(self) -> None:
        """Prepare the client; it connects on first use."""
        self._ytmusic: ytmusicapi.YTMusic | None = None
        # ytmusicapi changes its own state while it fetches timed lyrics.
        self._lock = threading.Lock()

    def _connected(self) -> ytmusicapi.YTMusic:
        if self._ytmusic is None:
            self._ytmusic = ytmusicapi.YTMusic(requests_session=TimeoutSession())
        return self._ytmusic

    def search_songs(self, query: str) -> list[dict[str, Any]]:
        """Search YouTube Music for songs."""
        with self._lock, _failures_are_temporary("YouTube Music search"):
            return list(self._connected().search(query, filter="songs", limit=5))

    def music_lyrics(self, video_id: str) -> dict[str, str]:
        """Return the lyrics YouTube Music shows for a song: ``synced``, ``plain`` or nothing."""
        with self._lock, _failures_are_temporary("YouTube Music lyrics"):
            ytmusic = self._connected()
            browse_id = ytmusic.get_watch_playlist(videoId=video_id, limit=1).get("lyrics")
            lyrics = ytmusic.get_lyrics(str(browse_id), timestamps=True) if browse_id else None
        if not lyrics or not lyrics["lyrics"]:
            return {}
        if lyrics["hasTimestamps"]:
            return {"synced": convert_to_lrc_lyrics([(line.text, line.start_time) for line in lyrics["lyrics"]])}
        return {"plain": lyrics["lyrics"]}

    def captions(
        self, video_id: str, languages: Sequence[str], translate_to: str, *, allow_generated: bool
    ) -> str | None:
        """Return a video's captions as LRC, or None when it has no suitable ones."""
        try:
            with _failures_are_temporary("YouTube captions"):
                return self._captions(video_id, languages, translate_to, allow_generated=allow_generated)
        except ResourceTemporarilyUnavailable as err:
            if isinstance(err.__cause__, _NO_CAPTIONS):
                return None
            if isinstance(err.__cause__, RequestBlocked):
                raise RateLimited(*err.args, backoff_time=BLOCKED_BACKOFF) from err
            raise

    @staticmethod
    def _captions(video_id: str, languages: Sequence[str], translate_to: str, *, allow_generated: bool) -> str | None:
        available = list(YouTubeTranscriptApi(http_client=TimeoutSession()).list(video_id))
        transcript = pick_transcript(available, languages, allow_generated=allow_generated)
        if transcript is None:
            return None
        if translate_to and transcript.is_translatable and transcript.language_code != translate_to:
            offered = {language.language_code for language in transcript.translation_languages}
            if translate_to in offered:
                transcript = transcript.translate(translate_to)
        return captions_to_lrc(transcript.fetch())


def pick_transcript(
    transcripts: Sequence[Transcript], languages: Sequence[str], *, allow_generated: bool
) -> Transcript | None:
    """Pick captions: written ones in a preferred language, the only written ones, then generated ones."""
    written = [transcript for transcript in transcripts if not transcript.is_generated]
    if match := _in_language(written, languages):
        return match
    # A song's captions in a single language are nearly always in the language it is sung in.
    if len(written) == 1:
        return written[0]
    if not allow_generated:
        return None
    # YouTube generates captions only in the language it hears, so there is nothing to choose.
    return next((transcript for transcript in transcripts if transcript.is_generated), None)


def _in_language(transcripts: Sequence[Transcript], languages: Sequence[str]) -> Transcript | None:
    """Return the first match in order of preference; 'en' also matches 'en-GB', after an exact 'en'."""
    for language in languages:
        wanted = language.lower()
        for exact in (True, False):
            for transcript in transcripts:
                code = transcript.language_code.lower()
                if (code if exact else code.split("-")[0]) == wanted:
                    return transcript
    return None


def captions_to_lrc(captions: FetchedTranscript) -> str | None:
    """Convert captions to LRC, without music notes and sound descriptions such as [Music]."""
    lines: list[tuple[str, int]] = []
    for snippet in captions:
        text = " ".join(_NOTES.sub(" ", snippet.text).split())
        if text and not _SOUND_TAG.match(text):
            lines.append((text, round(snippet.start * 1000)))
    return convert_to_lrc_lyrics(lines) if len(lines) >= MIN_CAPTION_LINES else None
