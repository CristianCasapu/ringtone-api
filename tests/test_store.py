from datetime import UTC, datetime, timedelta

from app.store import JobStore


def test_atomic_roundtrip(tmp_path):
    s = JobStore(tmp_path)
    job = s.create("Artist - Song", ttl_hours=24)
    assert job.status == "queued" and len(job.id) == 12
    assert job.expires_at - job.created_at == timedelta(hours=24)
    s.save(job.model_copy(update={"progress": 42}))
    assert s.get(job.id).progress == 42
    assert not list(s.dir(job.id).glob("*.tmp"))
    assert [j.id for j in s.all()] == [job.id]


def test_get_rejects_path_tricks(tmp_path):
    s = JobStore(tmp_path)
    assert s.get("../etc") is None and s.get("") is None


def test_mark_interrupted(tmp_path):
    s = JobStore(tmp_path)
    a = s.create("a", 24)
    s.save(a.model_copy(update={"status": "analyzing"}))
    b = s.create("b", 24)
    s.save(b.model_copy(update={"status": "done"}))
    assert s.mark_interrupted() == 1
    got = s.get(a.id)
    assert got.status == "failed" and got.error.code == "INTERRUPTED"
    assert s.get(b.id).status == "done"


def test_find_by_video_only_done_and_fresh(tmp_path, monkeypatch):
    from app.models import Meta

    s = JobStore(tmp_path)
    meta = Meta(title="t", duration=10, video_id="vid12345678", source_url="u")
    a = s.create("a", 24)
    s.save(a.model_copy(update={"status": "done", "meta": meta}))
    assert s.find_by_video("vid12345678").id == a.id
    s.save(a.model_copy(update={"status": "done", "meta": meta,
                                "expires_at": datetime.now(UTC) - timedelta(minutes=1)}))  # fmt: skip
    assert s.find_by_video("vid12345678") is None


def test_delete(tmp_path):
    s = JobStore(tmp_path)
    a = s.create("a", 24)
    s.delete(a.id)
    assert s.get(a.id) is None and not s.dir(a.id).exists()
