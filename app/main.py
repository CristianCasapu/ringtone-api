import logging
import sys

from fastapi import FastAPI
from pydantic import ValidationError

import app as app_pkg
from app.api import public, router
from app.auth import RateLimiter
from app.config import Settings
from app.errors import install_error_handlers
from app.store import JobStore


def create_app(settings: Settings) -> FastAPI:
    api = FastAPI(title="Ringtone API", version=app_pkg.__version__)
    api.state.settings = settings
    api.state.limiter = RateLimiter(settings.RATE_LIMIT_PER_MIN)
    api.state.store = JobStore(settings.DATA_DIR)
    install_error_handlers(api)

    @api.middleware("http")
    async def rate_header(request, call_next):
        response = await call_next(request)
        remaining = getattr(request.state, "rate_remaining", None)
        if remaining is not None:
            response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response

    api.include_router(public)
    api.include_router(router)
    return api


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        settings = Settings()  # type: ignore[call-arg]
    except ValidationError as e:
        print(f"Configuration error (API_TOKEN must be set, min 24 chars): {e}", file=sys.stderr)
        raise SystemExit(2) from None
    import uvicorn

    uvicorn.run(create_app(settings), host="0.0.0.0", port=settings.APP_PORT, proxy_headers=True)


if __name__ == "__main__":
    main()
