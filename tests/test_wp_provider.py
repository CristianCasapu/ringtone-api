import json
from pathlib import Path

import httpx
import pytest

from app.pipeline.providers.wp import search_wp, wp_html_to_text

FIX = Path(__file__).parent / "fixtures" / "lyrics_ro"


def _content(name: str) -> str:
    return json.loads((FIX / name).read_text())[0]["content"]["rendered"]


def _client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _serve(name: str):
    body = (FIX / name).read_text()
    return lambda req: httpx.Response(200, text=body, headers={"content-type": "application/json"})


def test_versuri_org_text_has_one_verse_per_line_and_stanza_breaks():
    text = wp_html_to_text(_content("versuri_org_search.json"))
    lines = text.split("\n")
    assert lines[0].startswith("versul ")
    assert "" in lines  # stanza break
    assert all(line == "" or line.startswith("versul ") for line in lines)
    assert "\n\n\n" not in text


def test_versmuzica_text_drops_headings_and_embeds():
    text = wp_html_to_text(_content("versmuzica_search.json"))
    assert "Versuri" not in text and "JUNO" not in text and "YouTube" not in text
    assert text.split("\n")[0].startswith("versul ")
    assert "" in text.split("\n")


@pytest.mark.asyncio
async def test_search_returns_plain_lyrics_with_source_and_url():
    async with _client(_serve("versuri_org_search.json")) as c:
        lyr = await search_wp(c, "https://versuri.org", "versuri_org", "Smiley", "Melancolie")
    assert lyr.source == "versuri_org" and lyr.synced is False and lyr.lines == []
    assert lyr.text.startswith("versul ")
    assert lyr.url.startswith("https://versuri.org/")


@pytest.mark.asyncio
async def test_search_rejects_other_song():
    async with _client(_serve("versuri_org_search.json")) as c:
        assert await search_wp(c, "https://versuri.org", "versuri_org", "Smiley", "Vals") is None


@pytest.mark.asyncio
@pytest.mark.parametrize("resp", [httpx.Response(403, text="no"), httpx.Response(200, text="<html>")])
async def test_search_errors_give_none(resp):
    async with _client(lambda req: resp) as c:
        assert await search_wp(c, "https://versuri.org", "versuri_org", "Smiley", "Melancolie") is None


def test_album_footer_is_dropped():
    text = wp_html_to_text(
        "<p>versul 1<br>versul 2</p><p>Face parte din albumul: Ceva (2015)<br>"
        "Melodie lansata in anul 2016<br>Scris de: Cineva / Altcineva</p>"
    )
    assert text == "versul 1\nversul 2"


@pytest.mark.asyncio
async def test_falls_back_to_title_only_query():
    posts = json.loads((FIX / "versuri_org_search.json").read_text())
    seen = []

    def handler(req):
        seen.append(req.url.params["search"])
        if req.url.params["search"] == "Melancolie":
            return httpx.Response(200, json=posts)
        return httpx.Response(200, json=[])

    async with _client(handler) as c:
        lyr = await search_wp(c, "https://versuri.org", "versuri_org", "Smiley", "Melancolie")
    assert lyr is not None and seen == ["Smiley Melancolie", "Melancolie"]
