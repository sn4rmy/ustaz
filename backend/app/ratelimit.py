import math
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from app.api.deps import CurrentUser
from app.config import settings

WINDOW_SECONDS = 60

# Kept in memory: enough for one backend process. Several processes or servers
# would need a shared store such as Redis.
_hits: dict[str, deque[float]] = defaultdict(deque)
# Sync endpoints run in a thread pool, so two requests can change one key at once.
_lock = threading.Lock()


def seconds_to_wait(key: str, limit: int, now: float) -> float:
    # Sliding window: at most `limit` requests in the last WINDOW_SECONDS.
    with _lock:
        hits = _hits[key]
        while hits and hits[0] <= now - WINDOW_SECONDS:
            hits.popleft()
        if len(hits) >= limit:
            return hits[0] + WINDOW_SECONDS - now
        hits.append(now)
        return 0


def reset() -> None:
    with _lock:
        _hits.clear()


def check(key: str, limit: int) -> None:
    wait = seconds_to_wait(key, limit, time.monotonic())
    if wait > 0:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "too_many_requests",
            headers={"Retry-After": str(max(1, math.ceil(wait)))},
        )


def limit_by_ip(request: Request) -> None:
    # Sign-in has no user yet, so the client address is the key.
    ip = request.client.host if request.client else "unknown"
    check(f"auth:{ip}", settings.rate_limit_auth_per_minute)


def limit_by_user(user: CurrentUser) -> None:
    check(f"study:{user.id}", settings.rate_limit_study_per_minute)
