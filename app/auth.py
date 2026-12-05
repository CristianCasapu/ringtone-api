import hmac
import time
from collections import defaultdict, deque

from fastapi import Request

from app.errors import ApiError, ErrorCode


class RateLimiter:
    """Sliding 60 s window per key."""

    def __init__(self, per_min: int):
        self.per_min = per_min
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> int:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= self.per_min:
            raise ApiError(ErrorCode.RATE_LIMITED, 429)
        q.append(now)
        return self.per_min - len(q)


def require_token(request: Request) -> str:
    settings = request.app.state.settings
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(token.encode(), settings.API_TOKEN.encode()):
        raise ApiError(ErrorCode.UNAUTHORIZED, 401)
    # The header is added by the middleware in main.py, so error responses carry it too.
    request.state.rate_remaining = request.app.state.limiter.check(token)
    return token
