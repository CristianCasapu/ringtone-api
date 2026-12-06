"""Album, year and cover for a song the client already has: YouTube Music, then the iTunes Search API.

Both work without an account or a key. A result is taken only when artist and title match
(and the duration, when known), so a song never gets another song's cover."""

import asyncio
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from difflib import SequenceMatcher

import httpx

from app.models import SongMeta
from app.pipeline.match import THRESHOLD, norm

log = logging.getLogger(__name__)

ITUNES_URL = "https://itunes.apple.com/search"
MAX_DURATION_GAP = 15.0  # seconds; versions of the same song often differ by more
_BRACKETS = re.compile(r"\s*[(\[][^)\]]*[)\]]")


@dataclass(frozen=True)
class Candidate:
    title: str
    artist: str | None
    album: str | None
    duration: float | None
    cover_url: str | None
    year: int | None


YtmSearch = Callable[[str], list[Candidate]]


def _ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, norm(a), norm(b)).ratio()


def _title_score(wanted: str, title: str) -> float:
    return max(_ratio(wanted, title), _ratio(_BRACKETS.sub("", wanted), _BRACKETS.sub("", title)))


def pick(cands: list[Candidate], artist: str | None, title: str, duration: float | None) -> Candidate | None:
    """The matching candidate closest in duration; None when nothing is surely the same song."""
    ok = [c for c in cands if _title_score(title, c.title) >= THRESHOLD]
    if artist:
        ok = [c for c in ok if c.artist and _ratio(artist, c.artist) >= THRESHOLD]
    if duration:
        ok = [c for c in ok if c.duration and abs(c.duration - duration) <= MAX_DURATION_GAP]
        ok.sort(key=lambda c: abs(c.duration - duration))
    return ok[0] if ok else None


def from_ytmusic(r: dict) -> Candidate:
    thumbs = r.get("thumbnails") or []
    cover = thumbs[-1].get("url") if thumbs else None
    if cover:
        cover = re.sub(r"=w\d+-h\d+", "=w544-h544", cover)
    artists = ", ".join(a["name"] for a in r.get("artists") or [] if a.get("name")) or None
    year = r.get("year")
    return Candidate(
        title=r.get("title") or "",
        artist=artists,
        album=(r.get("album") or {}).get("name"),
        duration=r.get("duration_seconds"),
        cover_url=cover,
        year=int(year) if str(year or "").isdigit() else None,
    )


def search_ytmusic(query: str) -> list[Candidate]:
    """Blocking: call it in a thread."""
    from ytmusicapi import YTMusic

    return [from_ytmusic(r) for r in YTMusic().search(query, filter="songs", limit=5)]


def from_itunes(r: dict) -> Candidate:
    art = r.get("artworkUrl100")
    ms = r.get("trackTimeMillis")
    date = r.get("releaseDate") or ""
    return Candidate(
        title=r.get("trackName") or "",
        artist=r.get("artistName"),
        album=r.get("collectionName"),
        duration=ms / 1000 if ms else None,
        cover_url=art.replace("100x100bb", "600x600bb") if art else None,
        year=int(date[:4]) if date[:4].isdigit() else None,
    )


async def search_itunes(http: httpx.AsyncClient, query: str) -> list[Candidate]:
    r = await http.get(
        ITUNES_URL, params={"term": query, "entity": "song", "limit": 10, "country": "RO"}, timeout=15
    )
    r.raise_for_status()
    return [from_itunes(x) for x in r.json().get("results", [])]


def to_model(c: Candidate, source: str) -> SongMeta:
    return SongMeta(
        title=c.title, artist=c.artist, album=c.album, year=c.year, cover_url=c.cover_url, source=source
    )


async def lookup_meta(
    http: httpx.AsyncClient,
    artist: str | None,
    title: str,
    duration: float | None,
    ytm_search: YtmSearch | None = search_ytmusic,
) -> SongMeta | None:
    query = f"{artist} {title}" if artist else title
    if ytm_search is not None:
        try:
            results = await asyncio.to_thread(ytm_search, query)
            found = pick(results, artist, title, duration)
            log.debug(
                "meta: YouTube Music %d result(s) for %r, match=%s", len(results), query, found is not None
            )
            if found:
                return to_model(found, "ytmusic")
        except Exception as e:  # noqa: BLE001 - a failing source must not break the lookup
            log.warning("meta: YouTube Music: %s", e)
    try:
        results = await search_itunes(http, query)
        found = pick(results, artist, title, duration)
        log.debug("meta: iTunes %d result(s) for %r, match=%s", len(results), query, found is not None)
        if found:
            return to_model(found, "itunes")
    except (httpx.HTTPError, ValueError) as e:
        log.warning("meta: iTunes: %s", e)
    return None
