"""YouTube transcript fetching and formatting client."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import ytmusicapi
from youtube_transcript_api import YouTubeTranscriptApi

from .config import (
    CONF_ALLOW_GENERATED,
    CONF_LANGUAGES,
    CONF_TRANSLATE_TO,
)

LOGGER = logging.getLogger(__name__)


class YouTubeTranscriptClient:
    """Helper client for interacting with YouTube transcript API and YTMusic search."""

    def __init__(self, config: Any) -> None:
        self.config = config
        self._ytm: ytmusicapi.YTMusic | None = None
        self._transcript_cache: dict[str, str | None] = {}

    def get_ytm(self) -> ytmusicapi.YTMusic:
        """Get or initialize ytmusicapi client."""
        if self._ytm is None:
            self._ytm = ytmusicapi.YTMusic()
        return self._ytm

    async def search_youtube_video_id(self, query: str) -> str | None:
        """Search YouTube Music for a video ID."""
        def _search():
            try:
                LOGGER.debug("Searching YouTube Music for query: %s", query)
                results = self.get_ytm().search(query=query, filter="songs", limit=3)
                if results and len(results) > 0:
                    return results[0].get("videoId")
            except Exception as e:
                LOGGER.warning("Error searching YouTube Music: %s", e)
            return None

        return await asyncio.to_thread(_search)

    async def fetch_transcript_as_lrc(
        self, video_id: str, track_name: str | None = None, artist_name: str | None = None
    ) -> str | None:
        """Retrieve and format transcript as LRC from a YouTube Video ID, with fallback search."""
        cache_key = f"{video_id}:{track_name}:{artist_name}"
        if cache_key in self._transcript_cache:
            return self._transcript_cache[cache_key]

        languages_str = self.config.get_value(CONF_LANGUAGES, "en")
        languages = [lang.strip() for lang in languages_str.split(",") if lang.strip()]
        allow_generated = self.config.get_value(CONF_ALLOW_GENERATED, True)
        translate_to = self.config.get_value(CONF_TRANSLATE_TO, "")

        def _fetch():
            try:
                ytt_api = YouTubeTranscriptApi()

                def _get_from_id(v_id):
                    transcript_list = ytt_api.list(v_id)
                    transcript_obj = None
                    try:
                        transcript_obj = transcript_list.find_manually_created_transcript(languages)
                    except Exception:
                        pass
                    if not transcript_obj and allow_generated:
                        try:
                            transcript_obj = transcript_list.find_generated_transcript(languages)
                        except Exception:
                            pass
                    if not transcript_obj:
                        try:
                            transcript_obj = transcript_list.find_transcript(languages)
                        except Exception:
                            pass
                    return transcript_obj

                transcript_obj = None
                try:
                    transcript_obj = _get_from_id(video_id)
                except Exception as e:
                    LOGGER.debug("Failed to get transcript for primary Video ID %s: %s", video_id, e)

                if not transcript_obj and track_name and artist_name:
                    query = f"{track_name} {artist_name}"
                    LOGGER.info("Primary video has no transcript. Attempting fallback search for: %s", query)
                    try:
                        results = self.get_ytm().search(query=query, filter="songs", limit=5)
                        for item in results:
                            alt_id = item.get("videoId")
                            if alt_id and alt_id != video_id:
                                LOGGER.debug("Trying fallback alternative video ID: %s (%s)", alt_id, item.get("title"))
                                try:
                                    transcript_obj = _get_from_id(alt_id)
                                    if transcript_obj:
                                        LOGGER.info("Found transcript using alternative fallback Video ID: %s", alt_id)
                                        break
                                except Exception as alt_err:
                                    LOGGER.debug("Fallback alternative video ID %s failed: %s", alt_id, alt_err)
                    except Exception as search_err:
                        LOGGER.warning("Fallback search failed: %s", search_err)

                if not transcript_obj:
                    LOGGER.debug("No transcript found for Video ID %s (or fallbacks)", video_id)
                    return None

                if translate_to and transcript_obj.language_code != translate_to:
                    if transcript_obj.is_translatable:
                        translation_codes = [lang.language_code for lang in transcript_obj.translation_languages]
                        if translate_to in translation_codes:
                            LOGGER.debug("Translating transcript to %s", translate_to)
                            transcript_obj = transcript_obj.translate(translate_to)
                        else:
                            LOGGER.warning("Translation to %s not available", translate_to)
                    else:
                        LOGGER.warning("Transcript is not translatable")

                transcript_data = transcript_obj.fetch()
                lrc_lines = []
                for item in transcript_data:
                    start_sec = getattr(item, "start", 0)
                    text = getattr(item, "text", "").replace("\n", " ")
                    timestamp = self._seconds_to_lrc_timestamp(start_sec)
                    lrc_lines.append(f"{timestamp} {text}")

                result_str = "\n".join(lrc_lines)
                return result_str

            except Exception as e:
                LOGGER.warning("Failed to fetch transcript: %s", e)
                return None

        res = await asyncio.to_thread(_fetch)
        if len(self._transcript_cache) > 1000:
            for _ in range(100):
                self._transcript_cache.pop(next(iter(self._transcript_cache)), None)
        self._transcript_cache[cache_key] = res
        return res

    @staticmethod
    def _seconds_to_lrc_timestamp(seconds: float) -> str:
        """Convert float seconds to LRC timestamp [mm:ss.xx]."""
        minutes = int(seconds // 60)
        secs = seconds % 60
        return f"[{minutes:02d}:{secs:05.2f}]"
