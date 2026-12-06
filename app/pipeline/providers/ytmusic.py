"""Lyrics from YouTube Music (ytmusicapi, MIT; no account needed).

Romanian songs usually come as plain text (LyricFind), some songs with times (Musixmatch)."""

import logging
from collections.abc import Callable
from dataclasses import dataclass

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class YtmLyrics:
    timed: list[tuple[int, str]] | None  # (start ms, verse)
    text: str | None


YtmFetch = Callable[[str], YtmLyrics | None]


def fetch_ytmusic(video_id: str) -> YtmLyrics | None:
    """Blocking: call it in a thread. None when the song has no lyrics on YouTube Music."""
    from ytmusicapi import YTMusic

    yt = YTMusic()
    browse = yt.get_watch_playlist(video_id).get("lyrics")
    if not browse:
        return None
    found = yt.get_lyrics(browse, timestamps=True) or {}
    lines = found.get("lyrics")
    if not lines:
        return None
    if found.get("hasTimestamps"):
        return YtmLyrics(timed=[(int(x.start_time), x.text) for x in lines], text=None)
    return YtmLyrics(timed=None, text=str(lines))
