"""In-process job queue: MAX_JOBS asyncio workers; heavy analysis in a spawn-based process pool."""

import asyncio
import logging
import multiprocessing
from concurrent.futures import ProcessPoolExecutor

import httpx

from app.config import Settings
from app.pipeline.run import run_job, set_threads
from app.store import JobStore

log = logging.getLogger(__name__)


class Runner:
    def __init__(self, store: JobStore, settings: Settings, run=run_job, use_processes: bool = True):
        self.store, self.settings, self.run = store, settings, run
        self.use_processes = use_processes
        self.queue: asyncio.Queue[str] = asyncio.Queue()
        self.workers: list[asyncio.Task] = []
        self.pool: ProcessPoolExecutor | None = None
        self.http: httpx.AsyncClient | None = None

    async def start(self) -> None:
        n = self.settings.MAX_JOBS
        if self.use_processes:
            threads = max(self.settings.ANALYSIS_THREADS // n, 1)
            self.pool = ProcessPoolExecutor(
                max_workers=n,
                mp_context=multiprocessing.get_context("spawn"),
                initializer=set_threads,
                initargs=(threads,),
            )
        self.http = httpx.AsyncClient(follow_redirects=True)
        self.workers = [asyncio.create_task(self._work()) for _ in range(n)]

    def submit(self, job_id: str) -> None:
        self.queue.put_nowait(job_id)

    async def _work(self) -> None:
        while True:
            job_id = await self.queue.get()
            try:
                await self.run(job_id, self.store, self.settings, self.pool, self.http)
            except Exception:  # run_job records its own failures; this guards the worker
                log.exception("worker error on job %s", job_id)
            finally:
                self.queue.task_done()

    async def stop(self) -> None:
        for w in self.workers:
            w.cancel()
        await asyncio.gather(*self.workers, return_exceptions=True)
        if self.http:
            await self.http.aclose()
        if self.pool:
            self.pool.shutdown(wait=False, cancel_futures=True)
