import logging

from app.config import Settings


def test_log_level_defaults_to_info_and_rejects_junk(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "x" * 32)
    assert Settings().LOG_LEVEL == "INFO"
    monkeypatch.setenv("LOG_LEVEL", "LOUD")
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Settings()


def test_each_request_is_logged_without_the_token(client, caplog, auth):
    caplog.set_level(logging.INFO, logger="app.requests")
    client.get("/api/v1/lyrics", params={"title": "x"}, headers=auth)
    lines = [r.getMessage() for r in caplog.records if r.name == "app.requests"]
    assert any(m.startswith("GET /api/v1/lyrics?title=x ") for m in lines), lines
    assert not any(auth["Authorization"].split()[1] in m for m in lines)
