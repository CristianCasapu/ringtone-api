"""Lyrics lookup: LRCLIB (duration-checked), then YouTube subtitles, then none."""

import inspect
import logging
import re
from collections.abc import Awaitable, Callable

import httpx

import app
from app.models import Lyrics, Meta
from app.pipeline.lrc import parse_json3, parse_lrc, parse_vtt

log = logging.getLogger(__name__)
DURATION_TOLERANCE = 2.0
USER_AGENT = f"ringtone-api/{app.__version__} (+https://github.com/CristianCasapu/ringtone-api)"

_JUNK = re.compile(
    r"\s*[\(\[][^\)\]]*(official|video|audio|lyric|lyrics|visualizer|hd|4k|remaster)[^\)\]]*[\)\]]",
    re.I,
)
_FEAT = re.compile(r"\s+(ft\.?|feat\.?|featuring)\s+.*$", re.I)


def split_title(title: str) -> tuple[str | None, str]:
    clean = _JUNK.sub("", title).strip()
    for sep in (" - ", " – ", " — "):
        if sep in clean:
            artist, track = clean.split(sep, 1)
            return artist.strip(), _FEAT.sub("", track).strip()
    return None, _FEAT.sub("", clean).strip()


def _ok(item: dict, duration: float) -> bool:
    d = item.get("duration")
    return bool(item.get("syncedLyrics")) and d is not None and abs(d - duration) <= DURATION_TOLERANCE


async def _lrclib(meta: Meta, client: httpx.AsyncClient, base: str) -> str | None:
    artist, track = meta.artist, meta.track
    if not (artist and track):
        a2, t2 = split_title(meta.title)
        artist, track = artist or a2, track or t2
    headers = {"User-Agent": USER_AGENT}
    if artist:
        r = await client.get(
            f"{base}/api/get",
            params={"artist_name": artist, "track_name": track, "duration": round(meta.duration)},
            headers=headers,
            timeout=10,
        )
        if r.status_code == 200 and _ok(r.json(), meta.duration):
            return r.json()["syncedLyrics"]
    q = f"{artist} {track}" if artist else track
    r = await client.get(f"{base}/api/search", params={"q": q}, headers=headers, timeout=10)
    if r.status_code == 200:
        for item in r.json():
            if _ok(item, meta.duration):
                return item["syncedLyrics"]
    return None


Subtitles = dict | str | None


async def fetch_lyrics(
    meta: Meta,
    subtitles: Subtitles | Callable[[], Awaitable[Subtitles]],
    client: httpx.AsyncClient,
    lrclib_url: str,
) -> Lyrics:
    """`subtitles` may be a coroutine function: it is only called when LRCLIB has nothing."""
    try:
        lrc = await _lrclib(meta, client, lrclib_url.rstrip("/"))
    except (httpx.HTTPError, ValueError) as e:
        log.warning("lrclib lookup failed: %s", e)
        lrc = None
    if lrc:
        lines = parse_lrc(lrc, meta.duration)
        if lines:
            return Lyrics(source="lrclib", synced=True, lines=lines)
    if callable(subtitles):
        subtitles = subtitles()
        if inspect.isawaitable(subtitles):
            subtitles = await subtitles
    if subtitles:
        if isinstance(subtitles, str):
            lines = parse_vtt(subtitles, meta.duration)
        else:
            lines = parse_json3(subtitles, meta.duration)
        if lines:
            return Lyrics(source="youtube_subs", synced=True, lines=lines)
    return Lyrics(source="none", synced=False, lines=[])
