"""versuri.ro: its search runs only through Google in the browser, so we go artist page → song page."""

import html
import logging
import re

import httpx

from app.models import Lyrics
from app.pipeline.match import norm, title_matches
from app.pipeline.providers.wp import BROWSER_UA, TIMEOUT, wp_html_to_text

log = logging.getLogger(__name__)
BASE = "https://www.versuri.ro"
_SONG_LINK = re.compile(r'<a href="(/versuri/[^"]+/)"><b>(.*?)</b>', re.S)
_DIV = re.compile(r"<(/?)div\b", re.I)


def artist_slug(artist: str) -> str:
    return norm(artist.replace("'", "").replace("’", "")).replace(" ", "-")


def song_text(page: str) -> str:
    start = page.find('<div id="textdiv">')
    if start < 0:
        return ""
    depth, end = 0, len(page)
    for m in _DIV.finditer(page, start):
        depth += -1 if m.group(1) else 1
        if depth == 0:
            end = m.start()
            break
    return wp_html_to_text(page[start + len('<div id="textdiv">') : end])


async def _get(client: httpx.AsyncClient, path: str) -> str | None:
    r = await client.get(f"{BASE}{path}", headers={"User-Agent": BROWSER_UA}, timeout=TIMEOUT)
    return r.text if r.status_code == 200 else None


async def search_versuri_ro(client: httpx.AsyncClient, artist: str | None, title: str) -> Lyrics | None:
    if not artist:
        return None
    try:
        page = await _get(client, f"/artist/{artist_slug(artist)}/")
        if not page:
            return None
        for path, name in _SONG_LINK.findall(page):
            if title_matches(None, title, html.unescape(name)):
                song = await _get(client, path)
                text = song_text(song) if song else ""
                if text:
                    return Lyrics(source="versuri_ro", synced=False, lines=[], text=text, url=f"{BASE}{path}")
                return None
    except httpx.HTTPError as e:
        log.warning("versuri_ro lookup failed: %s", e)
    return None
