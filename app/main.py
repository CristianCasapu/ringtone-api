import asyncio
import contextlib
import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import ValidationError

import app as app_pkg
from app import logs
from app.api import public, root, router
from app.auth import RateLimiter
from app.cleanup import sweep
from app.config import Settings
from app.errors import install_error_handlers
from app.pipeline.ai import FileNameAI, providers_from
from app.runner import Runner
from app.store import JobStore

log = logging.getLogger(__name__)
CLEANUP_EVERY_S = 15 * 60


def create_app(settings: Settings, use_processes: bool = True) -> FastAPI:
    store = JobStore(settings.DATA_DIR)

    @asynccontextmanager
    async def lifespan(api: FastAPI):
        n = store.mark_interrupted()
        if n:
            log.warning("marked %d interrupted job(s) as failed", n)
        runner = Runner(store, settings, use_processes=use_processes)
        await runner.start()
        api.state.runner = runner

        async def cleanup_loop():
            while True:
                await asyncio.to_thread(sweep, store, settings.MAX_STORAGE_GB)
                await asyncio.sleep(CLEANUP_EVERY_S)

        cleaner = asyncio.create_task(cleanup_loop())
        try:
            yield
        finally:
            cleaner.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await cleaner
            await runner.stop()

    api = FastAPI(title="Ringtone API", version=app_pkg.__version__, lifespan=lifespan)
    api.state.settings = settings
    api.state.limiter = RateLimiter(settings.RATE_LIMIT_PER_MIN)
    api.state.jobs_limiter = RateLimiter(settings.RATE_LIMIT_JOBS_PER_MIN)
    api.state.store = store
    api.state.ai = FileNameAI(providers_from(settings), settings.LLM_TIMEOUT_S)
    install_error_handlers(api)
    logs.install(api)

    @api.middleware("http")
    async def rate_header(request, call_next):
        response = await call_next(request)
        remaining = getattr(request.state, "rate_remaining", None)
        if remaining is not None:
            response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response

    api.include_router(root)
    api.include_router(public)
    api.include_router(router)
    return api


def main() -> None:
    logging.basicConfig(level=logging.INFO, format=logs.FORMAT)
    try:
        settings = Settings()  # type: ignore[call-arg]
    except ValidationError as e:
        print(f"Configuration error (API_TOKEN must be set, min 24 chars): {e}", file=sys.stderr)
        raise SystemExit(2) from None
    logs.setup(settings.LOG_LEVEL)
    log.info("ringtone-api %s, log level %s", app_pkg.__version__, settings.LOG_LEVEL)
    for p in providers_from(settings):
        log.info("ai: %s %s, models %s", p.name, p.missing() or "ready", ",".join(p.models) or "-")
    import uvicorn

    # Our middleware logs each request with its duration; uvicorn's access log would repeat it.
    uvicorn.run(
        create_app(settings),
        host="0.0.0.0",
        port=settings.APP_PORT,
        proxy_headers=True,
        access_log=False,
        log_config=None,
    )


if __name__ == "__main__":
    main()
