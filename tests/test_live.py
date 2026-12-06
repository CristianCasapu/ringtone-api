"""Manual: bash tools/dev.sh pytest -m live tests/test_live.py (touches YouTube and LRCLIB)."""

import pytest

from app.pipeline.download import download


@pytest.mark.live
def test_real_download(tmp_path):
    r = download("Jonathan Coulton Code Monkey", tmp_path, lambda p: None)
    assert r.path.stat().st_size > 100_000
    assert r.meta.video_id and r.meta.duration > 60


@pytest.mark.live
@pytest.mark.parametrize(
    ("source", "artist", "title"),
    [("versuri_org", "Smiley", "Melancolie"), ("versmuzica", "JUNO", "Rana mea")],
)
async def test_live_romanian_sources(source, artist, title):
    import httpx

    from app.pipeline.providers.wp import RO_SOURCES, search_wp

    base = dict(RO_SOURCES)[source]
    async with httpx.AsyncClient(follow_redirects=True) as c:
        ly = await search_wp(c, base, source, artist, title)
    assert ly and ly.source == source and len(ly.text.splitlines()) > 8
    print(ly.url, "\n", ly.text[:120].replace("\n", " | "))


@pytest.mark.live
async def test_live_versuri_ro():
    import httpx

    from app.pipeline.providers.versuri_ro import search_versuri_ro

    async with httpx.AsyncClient(follow_redirects=True) as c:
        ly = await search_versuri_ro(c, "Holograf", "Acasa")
    assert ly and ly.source == "versuri_ro" and len(ly.text.splitlines()) > 8
    print(ly.url, len(ly.text.splitlines()), "lines")


@pytest.mark.live
def test_demucs_separates_a_real_tone(tmp_path, tone_file):
    """Needs the htdemucs model (downloaded on first use outside the image)."""
    from app.pipeline.separate import separate

    seen = []
    out = separate(tone_file, tmp_path / "sep", 8, seen.append)
    assert out.stat().st_size > 100_000 and seen and seen[-1] == 100
