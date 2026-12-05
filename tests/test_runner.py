import shutil
from types import SimpleNamespace

import httpx
import pytest

from app.errors import ApiError, ErrorCode
from app.models import LyricLine, Lyrics, Meta
from app.pipeline import run as run_mod
from app.pipeline.download import DownloadResult
from app.store import JobStore

VID = "abcdefghijk"


@pytest.fixture
def env(tmp_path, monkeypatch, settings, tone_file):
    ns = SimpleNamespace(store=JobStore(tmp_path), settings=settings, calls={"download": 0})

    def fake_download(query, workdir, progress, max_minutes=15):
        ns.calls["download"] += 1
        progress(20)
        dst = workdir / "source.m4a"
        shutil.copy(tone_file, dst)
        meta = Meta(title="Artist - Song", duration=22, video_id=VID, source_url="u")
        return DownloadResult(path=dst, meta=meta, subtitles=None)

    lyrics = Lyrics(
        source="lrclib",
        synced=True,
        lines=[LyricLine(start=1, end=4, text="la la"), LyricLine(start=13, end=16, text="na na"),
               LyricLine(start=17, end=20, text="la la")],
    )  # fmt: skip

    async def fake_lyrics(meta, subs, client, url):
        return ns.lyrics

    ns.lyrics = lyrics
    monkeypatch.setattr(run_mod, "download", fake_download)
    monkeypatch.setattr(run_mod, "fetch_lyrics", fake_lyrics)
    return ns


async def run(env, query="Artist - Song"):
    job = env.store.create(query, 24)
    async with httpx.AsyncClient() as http:
        await run_mod.run_job(job.id, env.store, env.settings, None, http)
    return env.store.get(job.id)


async def test_pipeline_happy(env):
    job = await run(env)
    assert job.status == "done" and job.progress == 100
    assert job.sections and job.sections[0].start == 0
    assert job.sections[-1].end == pytest.approx(job.meta.duration, abs=0.01)
    assert job.meta.duration == pytest.approx(22.0, abs=0.1)
    d = env.store.dir(job.id)
    assert (d / "listen.m4a").is_file() and (d / "waveform.json").is_file()
    assert not (d / "analysis.wav").exists() and not (d / "source.m4a").exists()
    assert set(job.links) >= {"audio", "waveform", "ringtone"}


async def test_no_lyrics_done(env):
    env.lyrics = Lyrics(source="none", synced=False, lines=[])
    job = await run(env)
    assert job.status == "done" and job.lyrics.synced is False
    assert all(s.source == "audio" for s in job.sections)


async def test_download_error_fails(env, monkeypatch):
    def boom(*a, **k):
        raise ApiError(ErrorCode.DOWNLOAD_FAILED, 502, reason="nope")

    monkeypatch.setattr(run_mod, "download", boom)
    job = await run(env)
    assert job.status == "failed" and job.error.code == "DOWNLOAD_FAILED"


async def test_unexpected_error_is_internal(env, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("kaput")

    monkeypatch.setattr(run_mod, "fuse", boom)
    job = await run(env)
    assert job.status == "failed" and job.error.code == "INTERNAL"


async def test_dedupe_by_video(env):
    first = await run(env)
    second = await run(env)
    assert second.status == "done" and second.id != first.id
    assert second.sections == first.sections
    assert (env.store.dir(second.id) / "listen.m4a").is_file()


async def test_runner_limits_concurrency(tmp_path, settings):
    import asyncio

    from app.runner import Runner

    store = JobStore(tmp_path)
    state = {"now": 0, "max": 0, "done": []}

    async def fake_run(job_id, store, settings, pool, http):
        state["now"] += 1
        state["max"] = max(state["max"], state["now"])
        await asyncio.sleep(0.05)
        state["now"] -= 1
        state["done"].append(job_id)

    runner = Runner(store, settings.model_copy(update={"MAX_JOBS": 2}), run=fake_run, use_processes=False)
    await runner.start()
    ids = [store.create(str(i), 24).id for i in range(5)]
    for i in ids:
        runner.submit(i)
    await asyncio.wait_for(runner.queue.join(), 5)
    await runner.stop()
    assert sorted(state["done"]) == sorted(ids)
    assert state["max"] == 2


def test_startup_marks_interrupted(settings):
    from fastapi.testclient import TestClient

    from app.main import create_app

    store = JobStore(settings.DATA_DIR)
    j = store.create("x", 24)
    store.save(j.model_copy(update={"status": "downloading"}))
    with TestClient(create_app(settings, use_processes=False)):
        pass
    assert store.get(j.id).error.code == "INTERRUPTED"


@pytest.mark.slow
async def test_pipeline_in_process_pool(env):
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor

    job = env.store.create("Artist - Song", 24)
    ctx = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(1, mp_context=ctx, initializer=run_mod.set_threads, initargs=(2,)) as pool:
        async with httpx.AsyncClient() as http:
            await run_mod.run_job(job.id, env.store, env.settings, pool, http)
    assert env.store.get(job.id).status == "done"
