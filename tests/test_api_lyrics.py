import json
from pathlib import Path

import httpx

import app.api as api_mod
import app.pipeline.lyrics as lyrics_mod

RO = "https://ro.test"
WP = json.loads((Path(__file__).parent / "fixtures" / "lyrics_ro" / "versuri_org_search.json").read_text())


def _web(monkeypatch, wp_posts):
    """Real lookup chain over a fake web: LRCLIB misses, the Romanian site returns `wp_posts`."""

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "ro.test":
            return httpx.Response(200, json=wp_posts)
        if req.url.path == "/api/search":
            return httpx.Response(200, json=[])
        return httpx.Response(404)

    real = lyrics_mod.lookup_lyrics

    async def fake(_client, *args, **kw):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await real(c, *args, **kw)

    monkeypatch.setattr(lyrics_mod, "RO_SOURCES", [("versuri_org", RO)])
    monkeypatch.setattr(api_mod, "lookup_lyrics", fake)


def test_lyrics_requires_token(client):
    assert client.get("/api/v1/lyrics", params={"title": "x"}).status_code == 401


def test_lyrics_from_romanian_site(client, auth, monkeypatch):
    _web(monkeypatch, WP)
    r = client.get(
        "/api/v1/lyrics", params={"artist": "Smiley", "title": "Melancolie", "duration": 210}, headers=auth
    )
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "versuri_org" and body["synced"] is False and body["lines"] == []
    assert body["text"].startswith("versul ") and body["url"]


def test_lyrics_not_found(client, auth, monkeypatch):
    _web(monkeypatch, [])
    r = client.get("/api/v1/lyrics", params={"artist": "Nimeni", "title": "Nimic"}, headers=auth)
    assert r.status_code == 404 and r.json()["error"]["code"] == "LYRICS_NOT_FOUND"
    r = client.get("/api/v1/lyrics", params={"title": "Nimic"}, headers={**auth, "Accept-Language": "en"})
    assert "not found" in r.json()["error"]["message"].lower()


def test_lyrics_validation(client, auth):
    assert client.get("/api/v1/lyrics", headers=auth).json()["error"]["code"] == "VALIDATION"
    r = client.get("/api/v1/lyrics", params={"title": "x", "duration": -1}, headers=auth)
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION"
