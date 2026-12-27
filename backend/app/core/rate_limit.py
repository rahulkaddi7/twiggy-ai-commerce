"""In-memory sliding-window rate limiter protecting OpenAI-backed chat endpoints."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import Request

from app.config import settings
from app.core.exceptions import RateLimitError
from app.db.models import User


class SlidingWindowLimiter:
    """Thread-safe in-memory sliding-window request rate limiter."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_seconds: int, *, error_message: str) -> None:
        if limit <= 0:
            return
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._events[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                raise RateLimitError(error_message)
            bucket.append(now)

    def clear(self) -> None:
        with self._lock:
            self._events.clear()


chat_rate_limiter = SlidingWindowLimiter()


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip() or "unknown"
    return request.client.host if request.client else "unknown"


def enforce_chat_rate_limit(request: Request, user: User) -> None:
    """Enforce per-user and per-IP quotas on LLM-backed chat calls outside test mode."""
    if settings.ENVIRONMENT == "test":
        return

    ip = _client_ip(request)
    chat_rate_limiter.check(
        f"chat:ip:{ip}",
        settings.CHAT_IP_RATE_LIMIT_PER_MINUTE,
        60,
        error_message="Too many chat requests from this IP. Please wait a minute before trying again.",
    )
    chat_rate_limiter.check(
        f"chat:user:min:{user.id}",
        settings.CHAT_RATE_LIMIT_PER_MINUTE,
        60,
        error_message="You're sending messages too quickly. Please wait a minute.",
    )
    chat_rate_limiter.check(
        f"chat:user:day:{user.id}",
        settings.CHAT_DAILY_LIMIT_PER_USER,
        86400,
        error_message="Daily chat limit reached for this account to protect AI usage quotas.",
    )
