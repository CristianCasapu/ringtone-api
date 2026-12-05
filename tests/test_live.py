"""Manual: bash tools/dev.sh pytest -m live tests/test_live.py (touches YouTube and LRCLIB)."""

import pytest

from app.pipeline.download import download


@pytest.mark.live
def test_real_download(tmp_path):
    r = download("Jonathan Coulton Code Monkey", tmp_path, lambda p: None)
    assert r.path.stat().st_size > 100_000
    assert r.meta.video_id and r.meta.duration > 60
