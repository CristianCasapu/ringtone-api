from datetime import UTC, datetime, timedelta

from app.cleanup import sweep
from app.store import JobStore


def test_ttl_then_size(tmp_path):
    s = JobStore(tmp_path)
    now = datetime.now(UTC)
    expired = s.create("expired", 24)
    s.save(expired.model_copy(update={"status": "done", "expires_at": now - timedelta(hours=1)}))
    old = s.create("old", 24)
    s.save(old.model_copy(update={"status": "done", "created_at": now - timedelta(hours=5)}))
    (s.dir(old.id) / "listen.m4a").write_bytes(b"x" * 3000)
    busy = s.create("busy", 24)
    s.save(busy.model_copy(update={"status": "analyzing", "expires_at": now - timedelta(hours=1)}))
    (s.dir(busy.id) / "source.webm").write_bytes(b"x" * 3000)
    deleted = sweep(s, max_gb=4000 / 1e9)
    assert set(deleted) == {expired.id, old.id}
    assert s.get(busy.id) is not None


def test_nothing_to_do(tmp_path):
    s = JobStore(tmp_path)
    j = s.create("fresh", 24)
    s.save(j.model_copy(update={"status": "done"}))
    assert sweep(s, max_gb=20) == []
