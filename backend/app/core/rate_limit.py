import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import HTTPException, status

from app.core.config import get_settings


class RateLimiter:
    """In-memory sliding window rate limiter with optional Redis backing."""

    def __init__(self) -> None:
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._redis = None
        settings = get_settings()
        if settings.REDIS_URL:
            try:
                import redis
                client = redis.from_url(settings.REDIS_URL, socket_connect_timeout=1)
                client.ping()
                self._redis = client
            except Exception:
                self._redis = None

    def check(self, key: str, limit_per_minute: int | None = None) -> None:
        limit = limit_per_minute or get_settings().AI_RATE_LIMIT_PER_MINUTE
        now = time.time()
        window = 60.0

        if self._redis is not None:
            try:
                rkey = f"adwise:rl:{key}:{int(now // 60)}"
                count = self._redis.incr(rkey)
                if count == 1:
                    self._redis.expire(rkey, 65)
                if count > limit:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail=f"Rate limit exceeded ({limit} requests/minute). Please retry shortly.",
                    )
                return
            except HTTPException:
                raise
            except Exception:
                pass

        dq = self._hits[key]
        while dq and now - dq[0] > window:
            dq.popleft()
        if len(dq) >= limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded ({limit} requests/minute). Please retry shortly.",
            )
        dq.append(now)


rate_limiter = RateLimiter()
