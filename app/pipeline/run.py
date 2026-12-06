"""One job end to end: download → listen copy → lyrics → analysis (worker process) → sections."""

import asyncio
import json
import logging
import os
import shutil
from concurrent.futures import Executor

import httpx

from app.config import Settings
from app.errors import ApiError, ErrorCode
from app.i18n import t
from app.models import ErrorBody, Job
from app.pipeline.audio import probe_duration, to_analysis_wav, to_listen_m4a
from app.pipeline.download import download, fetch_subtitles
from app.pipeline.fusion import fuse
from app.pipeline.lyrics import fetch_lyrics
from app.pipeline.providers.ytmusic import fetch_ytmusic
from app.store import JobStore

log = logging.getLogger(__name__)
SHARED_FILES = ("listen.m4a", "waveform.json")


def set_threads(n: int) -> None:
    """Worker-process initializer: cap BLAS/OpenMP/numba threads before numpy loads."""
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMBA_NUM_THREADS"):
        os.environ[var] = str(n)


def analyze_audio(wav, duration: float, threads: int):
    """CPU-heavy part; picklable for ProcessPoolExecutor."""
    from app.pipeline.structure import analyze_structure
    from app.pipeline.waveform import peaks, vocal_free_spans

    return peaks(wav), vocal_free_spans(wav), analyze_structure(wav, duration, threads)


def fail(store: JobStore, job: Job, err: ApiError) -> Job:
    body = ErrorBody(code=err.code, message=t(f"error.{err.code}", "ro", **err.params), details=err.params)
    job = job.model_copy(update={"status": "failed", "error": body})
    store.save(job)
    return job


def links(job_id: str) -> dict[str, str]:
    base = f"/api/v1/jobs/{job_id}"
    return {
        "self": base,
        "audio": f"{base}/audio",
        "waveform": f"{base}/waveform",
        "ringtone": f"{base}/ringtone",
    }


async def run_job(
    job_id: str, store: JobStore, settings: Settings, pool: Executor | None, http: httpx.AsyncClient
) -> None:
    job = store.get(job_id)
    if job is None:
        return
    d = store.dir(job_id)

    def update(**kw) -> Job:
        nonlocal job
        job = job.model_copy(update=kw)
        store.save(job)
        return job

    def progress(p: int) -> None:
        if p >= job.progress + 5:
            update(progress=p)

    try:
        log.info("job %s started query=%r", job_id, job.query)
        update(status="downloading", progress=5)
        res = await asyncio.to_thread(download, job.query, d, progress, settings.MAX_SONG_MINUTES)

        twin = store.find_by_video(res.meta.video_id)
        if twin and twin.id != job_id:
            for name in SHARED_FILES:
                shutil.copy2(store.dir(twin.id) / name, d / name)
            res.path.unlink(missing_ok=True)
            update(status="done", progress=100, meta=twin.meta, lyrics=twin.lyrics,
                   sections=twin.sections, links=links(job_id))  # fmt: skip
            log.info("job %s reused job %s (same video)", job_id, twin.id)
            return

        listen = await asyncio.to_thread(to_listen_m4a, res.path, d / "listen.m4a")
        duration = await asyncio.to_thread(probe_duration, listen)
        meta = res.meta.model_copy(update={"duration": round(duration, 3)})
        log.info(
            "job %s downloaded %r - %r (%.0fs, video %s)",
            job_id,
            meta.artist,
            meta.track,
            duration,
            meta.video_id,
        )
        update(status="lyrics", progress=45, meta=meta)

        async def subtitles():
            return await asyncio.to_thread(fetch_subtitles, meta.video_id, d)

        lyrics = await fetch_lyrics(
            meta, subtitles, http, settings.LRCLIB_URL, fetch_ytmusic if settings.YTMUSIC_LYRICS else None
        )
        for f in d.glob("subs.*"):
            f.unlink(missing_ok=True)
        log.info(
            "job %s lyrics source=%s synced=%s lines=%d",
            job_id,
            lyrics.source,
            lyrics.synced,
            len(lyrics.lines),
        )
        update(status="analyzing", progress=55, lyrics=lyrics)

        wav = await asyncio.to_thread(to_analysis_wav, res.path, d / "analysis.wav")
        threads = max(settings.ANALYSIS_THREADS // settings.MAX_JOBS, 1)
        if pool is None:
            pk, quiet, segs = await asyncio.to_thread(analyze_audio, wav, duration, threads)
        else:
            loop = asyncio.get_running_loop()
            pk, quiet, segs = await loop.run_in_executor(pool, analyze_audio, wav, duration, threads)
        (d / "waveform.json").write_text(json.dumps({"per_second": 100, "peaks": pk}))
        sections = fuse(lyrics.lines, segs, quiet, duration, "ro")
        wav.unlink(missing_ok=True)
        res.path.unlink(missing_ok=True)
        update(status="done", progress=100, sections=sections, links=links(job_id))
        log.info("job %s done, %d section(s)", job_id, len(sections))
    except ApiError as e:
        log.warning("job %s failed: %s %s", job_id, e.code, e.params)
        job = fail(store, job, e)
    except Exception:
        log.exception("job %s crashed", job_id)
        job = fail(store, job, ApiError(ErrorCode.INTERNAL, 500))
