"""GET /meta: album, year and cover for a song the client already has (no download)."""

import httpx
import pytest

import app.api as api_mod
import app.pipeline.meta as meta_mod
from app.pipeline.meta import Candidate, from_itunes, from_ytmusic, lookup_meta, pick

PLOAIA_LIVE = Candidate(
    "Dacă ploaia s-ar opri (ploaia)", "Cargo", "Spiritus Sanctus", 304, "https://img.test/a", None
)
PLOAIA_XXII = Candidate("Dacă ploaia s-ar opri", "Cargo", "XXII", 338, "https://img.test/b", None)
ALTA = Candidate("Pământul Deocamdată", "Mircea Vintilă", "Mielul", 213, "https://img.test/c", None)


def test_pick_closest_duration_among_matches():
    assert pick([PLOAIA_LIVE, PLOAIA_XXII], "Cargo", "Daca ploaia s-ar opri", 337) == PLOAIA_XXII
    assert pick([PLOAIA_LIVE, PLOAIA_XXII], "Cargo", "Daca ploaia s-ar opri", 303.5) == PLOAIA_LIVE


def test_pick_rejects_another_song_of_the_same_artist():
    assert pick([ALTA], "Mircea Vintila", "Te-am sarutat pe ganduri", 194) is None


def test_pick_rejects_another_artist_and_far_durations():
    assert pick([PLOAIA_XXII], "Holograf", "Daca ploaia s-ar opri", None) is None
    assert pick([PLOAIA_XXII], "Cargo", "Daca ploaia s-ar opri", 200) is None


def test_pick_without_artist_or_duration_uses_the_title():
    assert pick([ALTA, PLOAIA_XXII], None, "Dacă ploaia s-ar opri", None) == PLOAIA_XXII


def test_ytmusic_result_is_parsed_with_a_big_cover():
    raw = {
        "title": "Ochii tăi",
        "artists": [{"name": "Holograf"}],
        "album": {"name": "Undeva departe"},
        "duration_seconds": 232,
        "year": None,
        "thumbnails": [
            {"url": "https://lh3.test/x=w60-h60-l90-rj"},
            {"url": "https://lh3.test/x=w120-h120-l90-rj"},
        ],
    }
    c = from_ytmusic(raw)
    assert (c.title, c.artist, c.album, c.duration) == ("Ochii tăi", "Holograf", "Undeva departe", 232)
    assert c.cover_url == "https://lh3.test/x=w544-h544-l90-rj"
    assert from_ytmusic({"title": "x"}).cover_url is None


def test_itunes_result_is_parsed_with_a_big_cover_and_the_year():
    raw = {
        "trackName": "Ochii tăi",
        "artistName": "Holograf",
        "collectionName": "Best Of",
        "trackTimeMillis": 233213,
        "releaseDate": "1997-01-01T08:00:00Z",
        "artworkUrl100": "https://is1.test/thumb/x/100x100bb.jpg",
    }
    c = from_itunes(raw)
    assert (c.title, c.album, c.duration, c.year) == ("Ochii tăi", "Best Of", 233.213, 1997)
    assert c.cover_url == "https://is1.test/thumb/x/600x600bb.jpg"


def _itunes(results):
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.host == "itunes.apple.com"
        return httpx.Response(200, json={"resultCount": len(results), "results": results})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


ITUNES_OCHII = {
    "trackName": "Ochii tăi", "artistName": "Holograf", "collectionName": "Best Of",
    "trackTimeMillis": 233000, "artworkUrl100": "https://is1.test/100x100bb.jpg",
}  # fmt: skip


@pytest.mark.asyncio
async def test_lookup_prefers_youtube_music_then_itunes():
    ytm_hit = Candidate("Ochii tăi", "Holograf", "Undeva departe", 232, "https://lh3.test/y", None)
    async with _itunes([ITUNES_OCHII]) as http:
        found = await lookup_meta(http, "Holograf", "Ochii tai", 232, ytm_search=lambda q: [ytm_hit])
        assert found.source == "ytmusic" and found.album == "Undeva departe"
        found = await lookup_meta(http, "Holograf", "Ochii tai", 232, ytm_search=lambda q: [])
        assert found.source == "itunes" and found.album == "Best Of"


@pytest.mark.asyncio
async def test_lookup_survives_failing_sources():
    def boom(q):
        raise RuntimeError("YouTube Music down")

    def handler(req):
        return httpx.Response(503)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        assert await lookup_meta(http, "Holograf", "Ochii tai", None, ytm_search=boom) is None


def test_meta_requires_token(client):
    assert client.get("/api/v1/meta", params={"title": "x"}).status_code == 401


def test_meta_endpoint(client, auth, monkeypatch):
    async def fake(_http, artist, title, duration, **kw):
        assert (artist, title, duration) == ("Holograf", "Ochii tai", 232.0)
        return meta_mod.to_model(
            Candidate("Ochii tăi", "Holograf", "Undeva departe", 232, "https://lh3.test/y", 1996), "ytmusic"
        )

    monkeypatch.setattr(api_mod, "lookup_meta", fake)
    r = client.get(
        "/api/v1/meta", params={"artist": "Holograf", "title": "Ochii tai", "duration": 232}, headers=auth
    )
    assert r.status_code == 200
    assert r.json() == {
        "title": "Ochii tăi", "artist": "Holograf", "album": "Undeva departe", "year": 1996,
        "cover_url": "https://lh3.test/y", "source": "ytmusic",
    }  # fmt: skip


def test_meta_not_found(client, auth, monkeypatch):
    async def none(*a, **kw):
        return None

    monkeypatch.setattr(api_mod, "lookup_meta", none)
    r = client.get("/api/v1/meta", params={"title": "Nimic"}, headers=auth)
    assert r.status_code == 404 and r.json()["error"]["code"] == "META_NOT_FOUND"
