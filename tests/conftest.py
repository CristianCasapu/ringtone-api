import pytest

TOKEN = "t" * 32


@pytest.fixture
def settings(tmp_path):
    from app.config import Settings

    return Settings(API_TOKEN=TOKEN, DATA_DIR=tmp_path / "data", RATE_LIMIT_PER_MIN=5, YTMUSIC_LYRICS=False)


@pytest.fixture
def client(settings):
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app(settings, use_processes=False)) as c:
        yield c


@pytest.fixture
def auth():
    return {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture(scope="session")
def tone_file(tmp_path_factory):
    """10 s sine, 2 s silence, 10 s sine (22 s total), AAC in m4a."""
    import subprocess

    out = tmp_path_factory.mktemp("audio") / "tone.m4a"
    subprocess.run(
        [
            "ffmpeg", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=10",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=2",
            "-f", "lavfi", "-i", "sine=frequency=660:duration=10",
            "-filter_complex", "[0][1][2]concat=n=3:v=0:a=1",
            "-ar", "44100", "-ac", "1", "-c:a", "aac", "-b:a", "128k", str(out),
        ],
        check=True,
    )  # fmt: skip
    return out


@pytest.fixture(autouse=True)
def _no_romanian_sites(monkeypatch):
    """Tests never reach versuri.org / versmuzica.com; a test that needs them sets its own."""
    import app.pipeline.lyrics as lyrics_mod

    monkeypatch.setattr(lyrics_mod, "RO_SOURCES", [])
    monkeypatch.setattr(lyrics_mod, "VERSURI_RO", False)
