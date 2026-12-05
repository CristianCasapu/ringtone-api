import json
from pathlib import Path

import httpx
import respx

from app.models import Meta
from app.pipeline.lyrics import fetch_lyrics, split_title

URL = "https://lrclib.test"
LRC = "[00:01.00]hello\n[00:05.00]world"
SUBS = json.loads((Path(__file__).parent / "fixtures" / "subs.json3").read_text())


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
