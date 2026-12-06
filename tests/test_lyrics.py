import json
from pathlib import Path

import httpx
import respx

import app.pipeline.lyrics as lyrics_mod
from app.models import Meta
from app.pipeline.lyrics import fetch_lyrics, lookup_lyrics, split_title

URL = "https://lrclib.test"
LRC = "[00:01.00]hello\n[00:05.00]world"
SUBS = json.loads((Path(__file__).parent / "fixtures" / "subs.json3").read_text())


RO = "https://ro.test"
WP = json.loads((Path(__file__).parent / "fixtures" / "lyrics_ro" / "versuri_org_search.json").read_text())


def meta(**kw):
    base = dict(
        title="Artist - Song (Official Video)",
        duration=200.0,
        video_id="abc",
        source_url="https://youtu.be/abc",
    )
    return Meta(**{**base, **kw})


@respx.mock
async def test_get_rejected_by_duration_then_search_ok():
    respx.get(f"{URL}/api/get").respond(200, json={"duration": 210, "syncedLyrics": LRC})
    respx.get(f"{URL}/api/search").respond(
        200,
        json=[
            {"duration": 230, "syncedLyrics": LRC},
            {"duration": 201, "syncedLyrics": LRC},
        ],
    )
    async with httpx.AsyncClient() as c:
        ly = await fetch_lyrics(meta(artist="Artist", track="Song"), None, c, URL)
    assert ly.source == "lrclib" and ly.synced and len(ly.lines) == 2
    q = respx.calls[0].request.url.params
    assert q["artist_name"] == "Artist" and q["track_name"] == "Song"


@respx.mock
async def test_falls_back_to_subtitles():
    respx.get(f"{URL}/api/get").respond(404)
    respx.get(f"{URL}/api/search").respond(200, json=[])
    async with httpx.AsyncClient() as c:
        ly = await fetch_lyrics(meta(), SUBS, c, URL)
    assert ly.source == "youtube_subs" and ly.synced
    assert ly.lines[0].text == "hello world"


@respx.mock
async def test_nothing_found():
    respx.get(f"{URL}/api/get").respond(404)
    respx.get(f"{URL}/api/search").respond(200, json=[{"duration": 200, "syncedLyrics": None}])
    async with httpx.AsyncClient() as c:
        ly = await fetch_lyrics(meta(), None, c, URL)
    assert ly.source == "none" and not ly.synced and ly.lines == []


@respx.mock
async def test_network_error_is_not_fatal():
    respx.get(f"{URL}/api/get").mock(side_effect=httpx.ConnectError("down"))
    respx.get(f"{URL}/api/search").mock(side_effect=httpx.ConnectError("down"))
    async with httpx.AsyncClient() as c:
        ly = await fetch_lyrics(meta(), None, c, URL)
    assert ly.source == "none"


def test_split_title():
    assert split_title("Artist – Song (Official Video)") == ("Artist", "Song")
    assert split_title("Artist - Song ft. Other [Lyrics]") == ("Artist", "Song")
    assert split_title("Just A Title") == (None, "Just A Title")


@respx.mock
async def test_lazy_subtitles_only_when_lrclib_misses():
    respx.get(f"{URL}/api/get").respond(200, json={"duration": 200, "syncedLyrics": LRC})
    called = []

    async def subs():
        called.append(1)
        return None

    async with httpx.AsyncClient() as c:
        ly = await fetch_lyrics(meta(artist="Artist", track="Song"), subs, c, URL)
    assert ly.source == "lrclib" and called == []


@respx.mock
async def test_lazy_vtt_subtitles():
    respx.get(f"{URL}/api/get").respond(404)
    respx.get(f"{URL}/api/search").respond(200, json=[])

    async def subs():
        return "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nhey there\n"

    async with httpx.AsyncClient() as c:
        ly = await fetch_lyrics(meta(), subs, c, URL)
    assert ly.source == "youtube_subs" and ly.lines[0].text == "hey there"


@respx.mock
async def test_romanian_source_after_lrclib_miss(monkeypatch):
    monkeypatch.setattr(lyrics_mod, "RO_SOURCES", [("versuri_org", RO)])
    respx.get(f"{URL}/api/get").respond(404)
    respx.get(f"{URL}/api/search").respond(200, json=[])
    respx.get(f"{RO}/wp-json/wp/v2/posts").respond(200, json=WP)
    async with httpx.AsyncClient() as c:
        ly = await fetch_lyrics(meta(title="Smiley - Melancolie"), None, c, URL)
    assert ly.source == "versuri_org" and not ly.synced and ly.lines == []
    assert ly.text.startswith("versul ") and ly.url


@respx.mock
async def test_lrclib_hit_skips_romanian_sources(monkeypatch):
    monkeypatch.setattr(lyrics_mod, "RO_SOURCES", [("versuri_org", RO)])
    respx.get(f"{URL}/api/get").respond(200, json={"duration": 200, "syncedLyrics": LRC})
    ro = respx.get(f"{RO}/wp-json/wp/v2/posts").respond(200, json=WP)
    async with httpx.AsyncClient() as c:
        ly = await fetch_lyrics(meta(artist="Artist", track="Song"), None, c, URL)
    assert ly.source == "lrclib" and ly.text == "hello\nworld" and not ro.called


@respx.mock
async def test_subtitles_after_romanian_sources_miss(monkeypatch):
    monkeypatch.setattr(lyrics_mod, "RO_SOURCES", [("versuri_org", RO)])
    respx.get(f"{URL}/api/get").respond(404)
    respx.get(f"{URL}/api/search").respond(200, json=[])
    respx.get(f"{RO}/wp-json/wp/v2/posts").respond(200, json=[])
    async with httpx.AsyncClient() as c:
        ly = await fetch_lyrics(meta(), SUBS, c, URL)
    assert ly.source == "youtube_subs"


@respx.mock
async def test_lookup_without_duration_takes_first_synced():
    respx.get(f"{URL}/api/get").respond(200, json={"duration": 999, "syncedLyrics": LRC})
    async with httpx.AsyncClient() as c:
        ly = await lookup_lyrics(c, URL, "Artist", "Song", None)
    assert ly.source == "lrclib" and len(ly.lines) == 2


@respx.mock
async def test_versuri_ro_after_wordpress_sites_miss(monkeypatch):
    from app.models import Lyrics

    async def fake(_client, artist, title):
        return (
            Lyrics(source="versuri_ro", synced=False, text="versul 1", url="u")
            if artist == "Holograf"
            else None
        )

    monkeypatch.setattr(lyrics_mod, "VERSURI_RO", True)
    monkeypatch.setattr(lyrics_mod, "search_versuri_ro", fake)
    respx.get(f"{URL}/api/get").respond(404)
    respx.get(f"{URL}/api/search").respond(200, json=[])
    async with httpx.AsyncClient() as c:
        ly = await lookup_lyrics(c, URL, "Holograf", "Acasa", None)
    assert ly.source == "versuri_ro" and ly.text == "versul 1"


@respx.mock
async def test_romanian_text_gets_diacritics(monkeypatch):
    from app.models import Lyrics

    async def fake(_client, artist, title):
        return Lyrics(
            source="versuri_ro", synced=False, text="Esti tot ce mai am\nSi stiu ca nu esti aici", url="u"
        )

    monkeypatch.setattr(lyrics_mod, "VERSURI_RO", True)
    monkeypatch.setattr(lyrics_mod, "search_versuri_ro", fake)
    respx.get(f"{URL}/api/get").respond(404)
    respx.get(f"{URL}/api/search").respond(200, json=[])
    async with httpx.AsyncClient() as c:
        ly = await lookup_lyrics(c, URL, "Holograf", "Esti tot ce mai am", None)
    assert ly.text == "Ești tot ce mai am\nȘi știu ca nu ești aici" and ly.diacritics_restored


@respx.mock
async def test_synced_lines_get_diacritics_too():
    respx.get(f"{URL}/api/get").respond(
        200,
        json={"duration": 200, "syncedLyrics": "[00:01.00]Esti tu si nu stiu\n[00:05.00]Iti spun ca esti"},
    )
    async with httpx.AsyncClient() as c:
        ly = await lookup_lyrics(c, URL, "A", "B", 200.0)
    assert [x.text for x in ly.lines] == ["Ești tu și nu știu", "Îți spun ca ești"]
    assert ly.text == "Ești tu și nu știu\nÎți spun ca ești" and ly.diacritics_restored
