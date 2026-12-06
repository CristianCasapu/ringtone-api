import httpx
import pytest
import respx

from app.pipeline import lyrics as lyrics_mod
from app.pipeline.versions import lyrics_versions

LRCLIB = "https://lrclib.test"
LRC = (
    "[00:01.00]Dacă ploaia s-ar opri\n[00:05.00]Și cerul s-ar deschide\n"
    "[00:09.00]Aș rămâne\n[00:12.00]Lângă tine\n"
)
PLAIN = "Alt text cântat\nde altcineva\n\nstrofa doi\nfinal"


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    monkeypatch.setattr(lyrics_mod, "VERSURI_RO", False)


def _lrclib_items():
    return [
        {"artistName": "Altcineva", "trackName": "Daca ploaia s-ar opri", "duration": 200,
         "syncedLyrics": None, "plainLyrics": PLAIN},
        {"artistName": "Cargo", "trackName": "Dacă ploaia s-ar opri", "duration": 237, "syncedLyrics": LRC,
         "plainLyrics": "x"},
        {"artistName": "Cargo", "trackName": "Alta piesa", "duration": 237, "syncedLyrics": LRC},
    ]  # fmt: skip


CARGO_HTML = "<p>Dacă ploaia s-ar opri<br>Și cerul s-ar deschide<br>Aș rămâne<br>Lângă tine</p>"


def _wp_posts():
    return [
        {"title": {"rendered": "Cargo &#8211; Daca ploaia s-ar opri"}, "link": "https://versuri.org/a",
         "content": {"rendered": CARGO_HTML}},
        {"title": {"rendered": "Interpret Popular - Daca ploaia s-ar opri"}, "link": "https://versuri.org/b",
         "content": {"rendered": "<p>Versiune populară<br>cu alt text</p>"}},
    ]  # fmt: skip


@respx.mock
async def test_versions_by_title_with_the_asked_artist_first():
    lr = respx.get(f"{LRCLIB}/api/search").respond(200, json=_lrclib_items())
    respx.get("https://versuri.org/wp-json/wp/v2/posts").respond(200, json=_wp_posts())
    respx.get("https://versmuzica.com/wp-json/wp/v2/posts").respond(200, json=[])
    async with httpx.AsyncClient() as http:
        vs = await lyrics_versions(http, LRCLIB, "Cargo", "Dacă ploaia s-ar opri", 237)
    assert lr.calls[0].request.url.params["track_name"] == "Dacă ploaia s-ar opri"  # by title only
    first = vs[0]
    assert first.same_artist and first.lyrics.synced and first.lyrics.source == "lrclib"
    assert first.preview.split("\n")[0] == "Dacă ploaia s-ar opri" and len(first.preview.split("\n")) == 4
    sources = [(v.lyrics.source, v.artist) for v in vs]
    assert ("lrclib", "Altcineva") in sources and ("versuri_org", "Interpret Popular") in sources
    # versuri.org has the same text as LRCLIB's synced one: it is shown once, the synced one
    assert [s for s in sources if s[1] == "Cargo"] == [("lrclib", "Cargo")]
    assert all(v.lyrics.text for v in vs) and [v.id for v in vs] == [str(i + 1) for i in range(len(vs))]
    assert not any(v.title == "Alta piesa" for v in vs)


@respx.mock
async def test_identical_texts_appear_once_and_a_failing_source_is_skipped():
    respx.get(f"{LRCLIB}/api/search").respond(500)
    same = {
        "title": {"rendered": "X - Daca ploaia s-ar opri"},
        "link": "u",
        "content": {"rendered": "<p>Un vers</p>"},
    }
    respx.get("https://versuri.org/wp-json/wp/v2/posts").respond(200, json=[same])
    respx.get("https://versmuzica.com/wp-json/wp/v2/posts").mock(side_effect=httpx.ConnectError("down"))
    async with httpx.AsyncClient() as http:
        vs = await lyrics_versions(http, LRCLIB, None, "Daca ploaia s-ar opri", None)
    assert len(vs) == 1 and vs[0].artist == "X" and not vs[0].same_artist


def test_versions_route(client, auth, monkeypatch):
    import app.api as api

    async def none(*a, **k):
        return []

    monkeypatch.setattr(api, "lyrics_versions", none)
    r = client.get("/api/v1/lyrics/versions", params={"title": "Nimic"}, headers=auth)
    assert r.status_code == 404 and r.json()["error"]["code"] == "LYRICS_NOT_FOUND"
