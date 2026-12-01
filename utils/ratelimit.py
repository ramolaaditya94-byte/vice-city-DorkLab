"""A small in-memory limiter for failed sign-ins (per client IP). Enough for one server process."""
import threading
import time
from collections import defaultdict, deque

WINDOW = 600          # seconds
MAX_FAILURES = 10

_failures: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()


def _trim(q: deque, now: float) -> None:
    while q and now - q[0] > WINDOW:
        q.popleft()


def blocked(key: str) -> bool:
    with _lock:
        q = _failures[key]
        _trim(q, time.time())
        return len(q) >= MAX_FAILURES


def record_failure(key: str) -> None:
    with _lock:
        q = _failures[key]
        now = time.time()
        _trim(q, now)
        q.append(now)


def reset(key: str) -> None:
    with _lock:
        _failures.pop(key, None)
