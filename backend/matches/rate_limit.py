import threading
import time
from collections import defaultdict, deque

from django.conf import settings

try:
    import redis
except ImportError:  # pragma: no cover
    redis = None


_LOCK = threading.Lock()
_MEMORY_WINDOWS: dict[str, deque[float]] = defaultdict(deque)
_REDIS_CLIENT = None
_REDIS_INIT_DONE = False


def _get_redis_client():
    global _REDIS_CLIENT, _REDIS_INIT_DONE
    if _REDIS_INIT_DONE:
        return _REDIS_CLIENT
    _REDIS_INIT_DONE = True
    url = getattr(settings, "REDIS_URL", "")
    if not url or redis is None:
        return None
    try:
        client = redis.Redis.from_url(url, socket_connect_timeout=1.5, socket_timeout=1.5)
        client.ping()
        _REDIS_CLIENT = client
    except Exception:
        _REDIS_CLIENT = None
    return _REDIS_CLIENT


def reset_in_memory_rate_limits() -> None:
    """Helper for tests to clear rate-limit windows."""
    with _LOCK:
        _MEMORY_WINDOWS.clear()


def check_chat_rate_limit(
    match_id: str,
    user_id: int,
    limit: int = 5,
    window_seconds: float = 10.0,
) -> tuple[bool, float]:
    """
    Sliding-window rate limiter: allows `limit` messages per `window_seconds`
    per (match_id, user_id). Returns (allowed, retry_after_seconds).
    Uses Redis sorted sets when REDIS_URL is reachable, with thread-safe
    in-memory deque fallback.
    """
    key = f"krikbuzz:rl:chat:{match_id}:{user_id}"
    now = time.time()
    cutoff = now - window_seconds

    client = _get_redis_client()
    if client is not None:
        try:
            pipe = client.pipeline(transaction=True)
            pipe.zremrangebyscore(key, 0, cutoff)
            pipe.zcard(key)
            _, count = pipe.execute()
            if count >= limit:
                oldest = client.zrange(key, 0, 0, withscores=True)
                retry_after = max(0.5, window_seconds - (now - oldest[0][1])) if oldest else window_seconds
                return False, round(retry_after, 1)
            member = f"{now}:{time.monotonic_ns()}"
            pipe = client.pipeline(transaction=True)
            pipe.zadd(key, {member: now})
            pipe.expire(key, int(window_seconds) + 2)
            pipe.execute()
            return True, 0.0
        except Exception:
            # Fall through gracefully to in-memory limiter if Redis hiccups
            pass

    with _LOCK:
        dq = _MEMORY_WINDOWS[key]
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= limit:
            retry_after = max(0.5, window_seconds - (now - dq[0]))
            return False, round(retry_after, 1)
        dq.append(now)
        return True, 0.0
