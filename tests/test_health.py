def test_health_public(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    b = r.json()
    assert b["status"] == "ok"
    for k in ("version", "yt_dlp_version", "audio_engine"):
        assert b[k]


def test_main_refuses_without_token(monkeypatch):
    import pytest

    from app import main

    monkeypatch.delenv("API_TOKEN", raising=False)
    with pytest.raises(SystemExit) as e:
        main.main()
    assert e.value.code == 2


def test_root_redirects_to_docs(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code in (302, 307) and r.headers["location"] == "/docs"
