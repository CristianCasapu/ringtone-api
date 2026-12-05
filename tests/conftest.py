import pytest

TOKEN = "t" * 32


@pytest.fixture
def settings(tmp_path):
    from app.config import Settings

    return Settings(API_TOKEN=TOKEN, DATA_DIR=tmp_path / "data", RATE_LIMIT_PER_MIN=5)


@pytest.fixture
def client(settings):
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def auth():
    return {"Authorization": f"Bearer {TOKEN}"}
