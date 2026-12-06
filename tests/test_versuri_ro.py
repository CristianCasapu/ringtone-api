from pathlib import Path

import httpx

from app.pipeline.providers.versuri_ro import artist_slug, search_versuri_ro, song_text

FIX = Path(__file__).parent / "fixtures" / "lyrics_ro"
ARTIST = (FIX / "versuri_ro_artist.html").read_text()
SONG = (FIX / "versuri_ro_song.html").read_text()


def test_artist_slug():
    assert artist_slug("Holograf") == "holograf"
    assert artist_slug("Carla's Dreams") == "carlas-dreams"
    assert artist_slug("Ștefan Bănică Jr.") == "stefan-banica-jr"


def test_song_text_keeps_stanzas_and_drops_ads():
    assert song_text(SONG) == "versul 1\nversul 2\nversul 3\n\nRefren:\nversul 4\nversul 5"


def _client(pages: dict[str, str]) -> httpx.AsyncClient:
    def handler(req):
        body = pages.get(req.url.path)
        return httpx.Response(200, text=body) if body else httpx.Response(404, text="nu")

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_finds_song_through_artist_page():
    pages = {"/artist/holograf/": ARTIST, "/versuri/holograf-acasa/": SONG}
    async with _client(pages) as c:
        ly = await search_versuri_ro(c, "Holograf", "Acasă")
    assert ly.source == "versuri_ro" and not ly.synced and ly.lines == []
    assert ly.text.startswith("versul 1") and ly.url == "https://www.versuri.ro/versuri/holograf-acasa/"


async def test_unknown_title_or_artist_gives_none():
    async with _client({"/artist/holograf/": ARTIST}) as c:
        assert await search_versuri_ro(c, "Holograf", "Vals") is None
        assert await search_versuri_ro(c, "Nimeni", "Acasa") is None
        assert await search_versuri_ro(c, None, "Acasa") is None
