"""Every version of a song's lyrics, found by its title (owner, 2026-12-06).

A negative is often sung by someone else than the artist of the original, so the title leads: the artist only
ranks the versions (same artist first). The app shows them with a preview and the owner picks one to save.
Sources: LRCLIB (synced or plain), versuri.org, versmuzica.com and, when the artist is known, versuri.ro.
"""

import asyncio
import html
import logging
from dataclasses import dataclass

import httpx

from app.models import Lyrics, LyricsVersion
from app.pipeline import lyrics as lyrics_mod
from app.pipeline.lrc import parse_lrc
from app.pipeline.lyrics import USER_AGENT, _clean, _text, split_title
from app.pipeline.match import THRESHOLD, _ratio, norm, title_matches
from app.pipeline.providers.versuri_ro import search_versuri_ro
from app.pipeline.providers.wp import BROWSER_UA, RO_SOURCES, TIMEOUT, wp_html_to_text

log = logging.getLogger(__name__)

MAX_VERSIONS = 12
PER_SOURCE = 4
DURATION_TOLERANCE = 3


@dataclass
class Found:
    lyrics: Lyrics
    artist: str | None
    title: str | None
    duration: float | None = None


def _same_artist(wanted: str | None, found: str | None) -> bool:
    return bool(wanted and found) and _ratio(wanted, found) >= THRESHOLD


async def _lrclib(client: httpx.AsyncClient, base: str, title: str, duration: float | None) -> list[Found]:
    r = await client.get(
        f"{base}/api/search", params={"track_name": title}, headers={"User-Agent": USER_AGENT}, timeout=10
    )
    if r.status_code != 200:
        return []
    out = []
    for item in r.json():
        if not title_matches(None, title, item.get("trackName") or ""):
            continue
        d = item.get("duration")
        synced = item.get("syncedLyrics")
        plain = item.get("plainLyrics")
        if synced:
            lines = parse_lrc(synced, float(d) if d else (duration or 0))
            if lines:
                ly = Lyrics(source="lrclib", synced=True, lines=lines, text=_text(lines))
                out.append(Found(ly, item.get("artistName"), item.get("trackName"), d))
                continue
        if plain and plain.strip():
            ly = Lyrics(source="lrclib", synced=False, lines=[], text=plain.strip())
            out.append(Found(ly, item.get("artistName"), item.get("trackName"), d))
    return out


async def _wp(client: httpx.AsyncClient, base: str, source: str, title: str) -> list[Found]:
    r = await client.get(
        f"{base}/wp-json/wp/v2/posts",
        params={"search": title, "per_page": 20, "_fields": "title,link,content"},
        headers={"User-Agent": BROWSER_UA},
        timeout=TIMEOUT,
    )
    if r.status_code != 200:
        return []
    out = []
    for post in r.json():
        name = post["title"]["rendered"]
        if not title_matches(None, title, name):
            continue
        text = wp_html_to_text(post["content"]["rendered"])
        if text:
            a, t = split_title(html.unescape(name))
            out.append(
                Found(Lyrics(source=source, synced=False, lines=[], text=text, url=post.get("link")), a, t)
            )
    return out


async def _safe(name: str, coro) -> list[Found]:
    try:
        found = await coro
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
        log.warning("versions: %s failed: %s", name, e)
        return []
    log.debug("versions: %s gave %d", name, len(found))
    return found[:PER_SOURCE]


def _key(f: Found) -> str:
    return norm(f.lyrics.text or "")[:160]


async def lyrics_versions(
    client: httpx.AsyncClient, lrclib_url: str, artist: str | None, title: str, duration: float | None
) -> list[LyricsVersion]:
    tasks = [_safe("lrclib", _lrclib(client, lrclib_url.rstrip("/"), title, duration))]
    tasks += [_safe(source, _wp(client, base, source, title)) for source, base in RO_SOURCES]
    if artist and lyrics_mod.VERSURI_RO:

        async def versuri_ro():
            ly = await search_versuri_ro(client, artist, title)
            return [Found(ly, artist, title)] if ly else []

        tasks.append(_safe("versuri_ro", versuri_ro()))
    found = [f for group in await asyncio.gather(*tasks) for f in group]

    seen: set[str] = set()
    unique = []
    for f in found:
        k = _key(f)
        if k and k not in seen:
            seen.add(k)
            unique.append(f)

    def rank(f: Found) -> tuple:
        close = (
            duration is not None
            and f.duration is not None
            and abs(f.duration - duration) <= DURATION_TOLERANCE
        )
        return (not _same_artist(artist, f.artist), not f.lyrics.synced, not close)

    unique.sort(key=rank)
    versions = []
    for i, f in enumerate(unique[:MAX_VERSIONS]):
        clean = _clean(f.lyrics)
        text = clean.text or ""
        versions.append(
            LyricsVersion(
                id=str(i + 1),
                artist=f.artist,
                title=f.title,
                same_artist=_same_artist(artist, f.artist),
                preview="\n".join([x for x in text.split("\n") if x.strip()][:4]),
                lyrics=clean,
            )
        )
    log.info(
        "versions artist=%r title=%r -> %d (%s)", artist, title, len(versions),
        ",".join(f"{v.lyrics.source}:{v.artist}" for v in versions),
    )  # fmt: skip
    return versions
