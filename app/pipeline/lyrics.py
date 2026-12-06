"""Lyrics lookup: YouTube Music (jobs), LRCLIB (duration-checked), Romanian sites, subtitles, none."""

import asyncio
import inspect
import logging
import re
from collections.abc import Awaitable, Callable

import httpx

import app
from app.models import LyricLine, Lyrics, Meta
from app.pipeline.diacritics import fix_text
from app.pipeline.lrc import parse_json3, parse_lrc, parse_vtt
from app.pipeline.providers.versuri_ro import search_versuri_ro
from app.pipeline.providers.wp import RO_SOURCES, search_wp
from app.pipeline.providers.ytmusic import YtmFetch, YtmLyrics

VERSURI_RO = True  # tests switch it off; no test touches the real site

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


def _ok(item: dict, duration: float | None) -> bool:
    d = item.get("duration")
    if not item.get("syncedLyrics") or d is None:
        return False
    return duration is None or abs(d - duration) <= DURATION_TOLERANCE


async def _lrclib(
    artist: str | None, track: str, duration: float | None, client: httpx.AsyncClient, base: str
) -> tuple[str, float] | None:
    headers = {"User-Agent": USER_AGENT}
    if artist:
        params = {"artist_name": artist, "track_name": track}
        if duration is not None:
            params["duration"] = round(duration)
        r = await client.get(f"{base}/api/get", params=params, headers=headers, timeout=10)
        if r.status_code == 200 and _ok(r.json(), duration):
            return r.json()["syncedLyrics"], float(r.json()["duration"])
    q = f"{artist} {track}" if artist else track
    r = await client.get(f"{base}/api/search", params={"q": q}, headers=headers, timeout=10)
    if r.status_code == 200:
        for item in r.json():
            if _ok(item, duration):
                return item["syncedLyrics"], float(item["duration"])
    return None


Subtitles = dict | str | None


async def _subtitles(subtitles, duration: float) -> Lyrics | None:
    if callable(subtitles):
        subtitles = subtitles()
        if inspect.isawaitable(subtitles):
            subtitles = await subtitles
    if subtitles:
        if isinstance(subtitles, str):
            lines = parse_vtt(subtitles, duration)
        else:
            lines = parse_json3(subtitles, duration)
        if lines:
            return Lyrics(source="youtube_subs", synced=True, lines=lines, text=_text(lines))
    return None


def _text(lines) -> str:
    return "\n".join(line.text for line in lines)


def _clean(ly: Lyrics) -> Lyrics:
    """Correct Romanian diacritics in the text and in every synced line, in one pass."""
    if ly.lines:
        fixed, restored = fix_text("\n".join(x.text for x in ly.lines))
        parts = fixed.split("\n")
        if len(parts) != len(ly.lines):  # a line text with a newline in it: leave it all as is
            return ly
        lines = [x.model_copy(update={"text": t}) for x, t in zip(ly.lines, parts, strict=True)]
        return ly.model_copy(update={"lines": lines, "text": fixed, "diacritics_restored": restored})
    if ly.text:
        fixed, restored = fix_text(ly.text)
        return ly.model_copy(update={"text": fixed, "diacritics_restored": restored})
    return ly


async def lookup_lyrics(
    client: httpx.AsyncClient,
    lrclib_url: str,
    artist: str | None,
    title: str,
    duration: float | None,
    subtitles: Subtitles | Callable[[], Awaitable[Subtitles]] = None,
) -> Lyrics:
    """LRCLIB (synced), then the Romanian sites (plain text), then YouTube subtitles (jobs only).

    The result always comes with Romanian diacritics corrected (see app.pipeline.diacritics)."""
    return _clean(await _lookup(client, lrclib_url, artist, title, duration, subtitles))


def _ytm_timed(y: YtmLyrics | None, duration: float | None) -> Lyrics | None:
    if not y or not y.timed:
        return None
    verses = [(ms / 1000, t.strip()) for ms, t in y.timed if t.strip() and t.strip() not in ("♪", "♫")]
    if not verses:
        return None
    end = duration if duration is not None else verses[-1][0] + 5
    lines = [
        LyricLine(start=s, end=(verses[i + 1][0] if i + 1 < len(verses) else end), text=t)
        for i, (s, t) in enumerate(verses)
    ]
    return Lyrics(source="ytmusic", synced=True, lines=lines, text=_text(lines))


def _ytm_plain(y: YtmLyrics | None) -> Lyrics | None:
    if not y or not y.text or not y.text.strip():
        return None
    return Lyrics(source="ytmusic", synced=False, lines=[], text=y.text.strip())


async def _lookup(
    client: httpx.AsyncClient,
    lrclib_url: str,
    artist: str | None,
    title: str,
    duration: float | None,
    subtitles: Subtitles | Callable[[], Awaitable[Subtitles]] = None,
    ytm: YtmLyrics | None = None,
) -> Lyrics:
    log.debug("lyrics lookup artist=%r title=%r duration=%s", artist, title, duration)
    timed = _ytm_timed(ytm, duration)
    if timed:
        log.debug("lyrics: YouTube Music timed lines")
        return timed
    try:
        found = await _lrclib(artist, title, duration, client, lrclib_url.rstrip("/"))
    except (httpx.HTTPError, ValueError) as e:
        log.warning("lrclib lookup failed: %s", e)
        found = None
    if found:
        lines = parse_lrc(found[0], duration if duration is not None else found[1])
        if lines:
            log.debug("lyrics: LRCLIB synced")
            return Lyrics(source="lrclib", synced=True, lines=lines, text=_text(lines))
    log.debug("lyrics: LRCLIB has no synced lyrics")
    plain = _ytm_plain(ytm)
    if plain:
        log.debug("lyrics: YouTube Music plain text")
        return plain
    for source, base in RO_SOURCES:
        ly = await search_wp(client, base, source, artist, title)
        if ly:
            log.debug("lyrics: %s", source)
            return ly
        log.debug("lyrics: %s has nothing", source)
    if VERSURI_RO:
        ly = await search_versuri_ro(client, artist, title)
        if ly:
            log.debug("lyrics: versuri.ro")
            return ly
        log.debug("lyrics: versuri.ro has nothing")
    if duration is not None:
        ly = await _subtitles(subtitles, duration)
        if ly:
            return ly
    return Lyrics(source="none", synced=False, lines=[])


async def fetch_lyrics(
    meta: Meta,
    subtitles: Subtitles | Callable[[], Awaitable[Subtitles]],
    client: httpx.AsyncClient,
    lrclib_url: str,
    ytmusic: YtmFetch | None = None,
) -> Lyrics:
    """`subtitles` may be a coroutine function: it is only called when the other sources miss.

    `ytmusic` (jobs only) looks the video up on YouTube Music: timed lyrics from there win, plain ones
    come right after LRCLIB's synced ones."""
    artist, track = meta.artist, meta.track
    if not (artist and track):
        a2, t2 = split_title(meta.title)
        artist, track = artist or a2, track or t2
    ytm = None
    if ytmusic is not None:
        try:
            ytm = await asyncio.to_thread(ytmusic, meta.video_id)
        except Exception as e:  # an unofficial API: any failure just means "no lyrics from there"
            log.warning("youtube music lyrics failed: %s", e)
    return _clean(await _lookup(client, lrclib_url, artist, track, meta.duration, subtitles, ytm))
