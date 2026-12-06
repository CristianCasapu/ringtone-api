"""Negativ (song without vocals): the separation itself is simulated; the real Demucs run is a live test."""

import asyncio
import shutil
import sys
from pathlib import Path

import pytest

from app.instrumental import run_instrumental
from app.models import Instrumental, Meta
from app.pipeline import separate as sep_mod
from app.pipeline.run import links
from app.store import JobStore


def fake_separate(src: Path, out_dir: Path, threads: int, progress) -> Path:
    progress(50)
    out = out_dir / "no_vocals.wav"
    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(src, out.with_suffix(".m4a"))
    import subprocess

    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-i", str(out.with_suffix(".m4a")), str(out)], check=True
    )
    return out


def _done(store: JobStore, tone_file, duration=22.0) -> str:
    job = store.create("Artist - Song", 24)
    shutil.copy(tone_file, store.dir(job.id) / "listen.m4a")
    meta = Meta(title="Song", artist="Artist", duration=duration, video_id="dQw4w9WgXcQ", source_url="u")
    store.save(
        job.model_copy(update={"status": "done", "progress": 100, "meta": meta, "links": links(job.id)})
    )
    return job.id


async def test_separation_goes_queued_separating_done(tmp_path, settings, tone_file):
    store = JobStore(tmp_path)
    jid = _done(store, tone_file)
    seen = []

    def spy(src, out_dir, threads, progress):
        seen.append(store.get(jid).instrumental.status)
        return fake_separate(src, out_dir, threads, progress)

    store.save(store.get(jid).model_copy(update={"instrumental": Instrumental(status="queued")}))
    await run_instrumental(jid, store, settings, asyncio.Semaphore(1), spy)
    job = store.get(jid)
    assert seen == ["separating"]
    assert job.instrumental.status == "done" and job.instrumental.progress == 100
    assert job.links["instrumental"] == f"/api/v1/jobs/{jid}/instrumental"
    assert (store.dir(jid) / "instrumental.mp3").stat().st_size > 0
    assert not (store.dir(jid) / "separation").exists()


async def test_failed_separation_is_recorded_not_raised(tmp_path, settings, tone_file):
    store = JobStore(tmp_path)
    jid = _done(store, tone_file)

    def boom(src, out_dir, threads, progress):
        raise RuntimeError("demucs a căzut")

    store.save(store.get(jid).model_copy(update={"instrumental": Instrumental(status="queued")}))
    await run_instrumental(jid, store, settings, asyncio.Semaphore(1), boom)
    inst = store.get(jid).instrumental
    assert inst.status == "failed" and inst.error.code == "INTERNAL"
    assert store.get(jid).status == "done"  # the song itself stays usable


async def test_one_separation_at_a_time(tmp_path, settings, tone_file):
    store = JobStore(tmp_path)
    a, b = _done(store, tone_file), _done(store, tone_file)
    running, peak = 0, 0

    def slow(src, out_dir, threads, progress):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        import time

        time.sleep(0.2)
        running -= 1
        return fake_separate(src, out_dir, threads, progress)

    for j in (a, b):
        store.save(store.get(j).model_copy(update={"instrumental": Instrumental(status="queued")}))
    sem = asyncio.Semaphore(1)
    await asyncio.gather(
        run_instrumental(a, store, settings, sem, slow), run_instrumental(b, store, settings, sem, slow)
    )
    assert peak == 1
    assert store.get(a).instrumental.status == store.get(b).instrumental.status == "done"


def test_progress_is_read_from_demucs_output():
    assert sep_mod.parse_progress(" 40%|████     | 99.44/245.7 [01:16<01:46,  1.37seconds/s]") == 40
    assert sep_mod.parse_progress("Separating track /x.wav") is None


def test_separate_runs_the_command_and_reports_progress(tmp_path):
    script = tmp_path / "fake_demucs.py"
    script.write_text(
        "import sys, pathlib\n"
        "o = pathlib.Path(sys.argv[sys.argv.index('-o') + 1])\n"
        "out = o / 'htdemucs' / pathlib.Path(sys.argv[-1]).stem\n"
        "out.mkdir(parents=True)\n"
        "sys.stderr.write(' 10%|# | 1/10 [00:01<00:09]\\r 90%|#########| 9/10 [00:09<00:01]\\n')\n"
        "(out / 'no_vocals.wav').write_bytes(b'RIFF')\n"
    )
    src = tmp_path / "listen.m4a"
    src.write_bytes(b"x")
    seen = []
    out = sep_mod.separate(src, tmp_path / "sep", 4, seen.append, cmd=[sys.executable, str(script)])
    assert out.name == "no_vocals.wav" and out.read_bytes() == b"RIFF"
    assert seen == [10, 90]


def test_separate_failure_raises(tmp_path):
    src = tmp_path / "listen.m4a"
    src.write_bytes(b"x")
    with pytest.raises(RuntimeError):
        sep_mod.separate(
            src, tmp_path / "sep", 4, lambda p: None, cmd=[sys.executable, "-c", "raise SystemExit(3)"]
        )


# ---- API ----


@pytest.fixture
def done_id(client, tone_file):
    return _done(client.app.state.store, tone_file)


@pytest.fixture
def started(client):
    seen = []
    client.app.state.runner.submit_instrumental = seen.append
    return seen


def test_post_starts_once_and_is_idempotent(client, auth, done_id, started):
    r = client.post(f"/api/v1/jobs/{done_id}/instrumental", headers=auth)
    assert r.status_code == 202 and r.json()["instrumental"]["status"] == "queued"
    r2 = client.post(f"/api/v1/jobs/{done_id}/instrumental", headers=auth)
    assert r2.status_code == 200
    assert started == [done_id]


def test_post_on_unfinished_or_too_long_job(client, auth, tone_file, started):
    store = client.app.state.store
    queued = store.create("x", 24)
    assert client.post(f"/api/v1/jobs/{queued.id}/instrumental", headers=auth).status_code == 409
    long_id = _done(store, tone_file, duration=11 * 60)
    r = client.post(f"/api/v1/jobs/{long_id}/instrumental", headers=auth)
    assert r.status_code == 422 and r.json()["error"]["code"] == "TOO_LONG"
    assert started == []


def test_get_instrumental_states(client, auth, done_id, started, tone_file):
    url = f"/api/v1/jobs/{done_id}/instrumental"
    r = client.get(url, headers=auth)
    assert r.status_code == 404 and r.json()["error"]["code"] == "INSTRUMENTAL_NOT_REQUESTED"
    client.post(url, headers=auth)
    assert client.get(url, headers=auth).status_code == 409
    store = client.app.state.store
    shutil.copy(tone_file, store.dir(done_id) / "instrumental.m4a")
    store.save(
        store.get(done_id).model_copy(update={"instrumental": Instrumental(status="done", progress=100)})
    )
    r = client.get(url, headers=auth)
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mp4"
    assert "Artist%20-%20Song%20%28negativ%29.m4a" in r.headers["content-disposition"]
    shutil.copy(tone_file, store.dir(done_id) / "instrumental.mp3")  # new negatives are MP3 and win
    r = client.get(url, headers=auth)
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg"
    assert "Artist%20-%20Song%20%28negativ%29.mp3" in r.headers["content-disposition"]


def test_failed_can_be_retried(client, auth, done_id, started):
    from app.models import ErrorBody

    store = client.app.state.store
    err = ErrorBody(code="INTERNAL", message="x")
    store.save(
        store.get(done_id).model_copy(update={"instrumental": Instrumental(status="failed", error=err)})
    )
    r = client.post(f"/api/v1/jobs/{done_id}/instrumental", headers=auth)
    assert r.status_code == 202 and started == [done_id]


def test_restart_marks_running_separation_interrupted(tmp_path, tone_file):
    store = JobStore(tmp_path)
    jid = _done(store, tone_file)
    store.save(store.get(jid).model_copy(update={"instrumental": Instrumental(status="separating")}))
    store.mark_interrupted()
    inst = store.get(jid).instrumental
    assert inst.status == "failed" and inst.error.code == "INTERRUPTED"
    assert store.get(jid).status == "done"


async def test_runner_accepts_instrumental_from_a_worker_thread(tmp_path, settings, tone_file):
    """FastAPI runs sync routes in a thread pool: submitting from there must reach the event loop."""
    from app.runner import Runner

    store = JobStore(tmp_path)
    jid = _done(store, tone_file)
    store.save(store.get(jid).model_copy(update={"instrumental": Instrumental(status="queued")}))
    runner = Runner(store, settings, use_processes=False)
    runner.separate = fake_separate
    await runner.start()
    try:
        await asyncio.to_thread(runner.submit_instrumental, jid)
        for _ in range(100):
            if store.get(jid).instrumental.status == "done":
                break
            await asyncio.sleep(0.1)
        assert store.get(jid).instrumental.status == "done"
    finally:
        await runner.stop()
