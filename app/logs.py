"""Logging for the trial period (owner, 2026-12-06): one line per request, plus what each lyrics and metadata
lookup asked for and where the answer came from. Standard library `logging` only; LOG_LEVEL picks the level.

Never logged: the Authorization header (the API token travels only there) and request bodies."""

import logging
import time

from fastapi import FastAPI, Request

log = logging.getLogger("app.requests")
FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


def setup(level: str) -> None:
    logging.basicConfig(level=level, format=FORMAT, force=True)
    # httpx logs every outgoing call at INFO: useful while debugging, noise otherwise.
    logging.getLogger("httpx").setLevel(logging.INFO if level == "DEBUG" else logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def install(api: FastAPI) -> None:
    @api.middleware("http")
    async def log_requests(request: Request, call_next):
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            ms = (time.perf_counter() - start) * 1000
            if request.url.path.endswith("/health"):
                log.debug("%s %s %d %.0fms", request.method, request.url.path, status, ms)
            else:
                query = f"?{request.url.query}" if request.url.query else ""
                client = request.client.host if request.client else "-"
                log.info(
                    "%s %s%s %d %.0fms client=%s", request.method, request.url.path, query, status, ms, client
                )
