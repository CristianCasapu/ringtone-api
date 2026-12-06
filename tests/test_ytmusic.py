"""YouTube Music lyrics for jobs (owner, 2026-12-06): timed first, plain before the Romanian sites."""

import httpx
import respx

from app.pipeline.lyrics import fetch_lyrics
from app.pipeline.providers.ytmusic import YtmLyrics
from tests.test_lyrics import LRC, URL, meta

TIMED = YtmLyrics(
    timed=[(0, "♪"), (12_500, "Dacă pleci, ușa n-o mai închide"), (17_000, "Sper să treci")], text=None
)
PLAIN = YtmLyrics(timed=None, text="Daca pleci usa nu o mai inchide\nSper sa treci poate maine pe aici")


def fake(result, seen=None):
    def f(video_id):
        if seen is not None:
            seen.append(video_id)
        return result

    return f


@respx.mock
async def test_timed_youtube_music_lyrics_come_first():
    respx.get(f"{URL}/api/get").respond(200, json={"duration": 200, "syncedLyrics": LRC})
    seen = []
    async with httpx.AsyncClient() as c:
        ly = await fetch_lyrics(meta(artist="Cargo", track="Ploaia"), None, c, URL, ytmusic=fake(TIMED, seen))
    assert ly.source == "ytmusic" and ly.synced
    assert [(x.start, x.text) for x in ly.lines] == [
        (12.5, "Dacă pleci, ușa n-o mai închide"),
        (17.0, "Sper să treci"),
    ]
    assert ly.lines[0].end == 17.0 and ly.lines[-1].end == meta().duration
    assert seen == [meta().video_id]


@respx.mock
async def test_synced_lrclib_beats_plain_youtube_music():
    respx.get(f"{URL}/api/get").respond(200, json={"duration": 200, "syncedLyrics": LRC})
    async with httpx.AsyncClient() as c:
        ly = await fetch_lyrics(meta(artist="Cargo", track="Ploaia"), None, c, URL, ytmusic=fake(PLAIN))
    assert ly.source == "lrclib"


@respx.mock
async def test_plain_youtube_music_comes_before_the_other_sources_with_diacritics_fixed():
    respx.get(f"{URL}/api/get").respond(404)
    respx.get(f"{URL}/api/search").respond(200, json=[])
    async with httpx.AsyncClient() as c:
        ly = await fetch_lyrics(meta(), None, c, URL, ytmusic=fake(PLAIN))
    assert ly.source == "ytmusic" and not ly.synced
    first = ly.text.splitlines()[0]
    assert first.startswith("Dacă pleci") and first.endswith("închide")  # "usa/ușa" is ambiguous: left alone


@respx.mock
async def test_youtube_music_failure_is_not_fatal():
    respx.get(f"{URL}/api/get").respond(404)
    respx.get(f"{URL}/api/search").respond(200, json=[])

    def boom(video_id):
        raise RuntimeError("down")

    async with httpx.AsyncClient() as c:
        ly = await fetch_lyrics(meta(), None, c, URL, ytmusic=boom)
    assert ly.source == "none"
