"""The negativ: Demucs removes the vocals from a finished job's audio, one separation at a time."""

import asyncio
import logging
import shutil
from collections.abc import Callable

from app.config import Settings
from app.errors import ErrorCode
from app.i18n import t
from app.models import ErrorBody, Instrumental
from app.pipeline.audio import bitrate_kbps, to_negative_mp3
from app.store import JobStore

log = logging.getLogger(__name__)
MAX_SEPARATIONS = 1


async def run_instrumental(
    job_id: str, store: JobStore, settings: Settings, sem: asyncio.Semaphore, separate: Callable
) -> None:
    d = store.dir(job_id)
    work = d / "separation"

    def set_state(**kw) -> None:
        job = store.get(job_id)
        if job is None:
            return
        inst = (job.instrumental or Instrumental(status="queued")).model_copy(update=kw)
        update: dict = {"instrumental": inst}
        if inst.status == "done":
            update["links"] = {**job.links, "instrumental": f"/api/v1/jobs/{job_id}/instrumental"}
        store.save(job.model_copy(update=update))

    last = 0

    def progress(p: int) -> None:
        nonlocal last
        p = min(95, 5 + int(p * 0.9))
        if p >= last + 5:
            last = p
            set_state(progress=p)

    async with sem:
        try:
            set_state(status="separating", progress=5)
            wav = await asyncio.to_thread(
                separate, d / "listen.m4a", work, settings.ANALYSIS_THREADS, progress
            )
            source = await asyncio.to_thread(bitrate_kbps, d / "listen.m4a")
            await asyncio.to_thread(to_negative_mp3, wav, d / "instrumental.mp3", source)
            set_state(status="done", progress=100, error=None)
        except Exception:
            log.exception("instrumental for job %s failed", job_id)
            code = ErrorCode.INTERNAL
            set_state(status="failed", error=ErrorBody(code=code, message=t(f"error.{code}", "ro")))
        finally:
            shutil.rmtree(work, ignore_errors=True)
