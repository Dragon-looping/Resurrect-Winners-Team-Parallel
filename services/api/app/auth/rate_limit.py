"""In-process throttling of failed warehouse logins (one API process per deployment)."""

from collections import deque
from threading import Lock
import time

MAX_FAILURES = 20
WINDOW_SECONDS = 300
MAX_TRACKED_LOGINS = 10_000


class LoginThrottle:
    """Limit failed attempts per login ID, independent of spoofable client addresses."""

    def __init__(self) -> None:
        self._failures: dict[str, deque[float]] = {}
        self._lock = Lock()

    def retry_after(self, login_id: str) -> int:
        """Return seconds to wait, or 0 when another attempt is allowed."""
        with self._lock:
            recent = self._prune(login_id)
            if recent is None or len(recent) < MAX_FAILURES:
                return 0
            return max(1, int(recent[0] + WINDOW_SECONDS - time.monotonic()) + 1)

    def record_failure(self, login_id: str) -> None:
        """Count one failed attempt."""
        with self._lock:
            if login_id not in self._failures and len(self._failures) >= MAX_TRACKED_LOGINS:
                self._failures.pop(next(iter(self._failures)))
            self._failures.setdefault(login_id, deque(maxlen=MAX_FAILURES)).append(time.monotonic())

    def reset(self) -> None:
        """Forget all recorded failures."""
        with self._lock:
            self._failures.clear()

    def _prune(self, login_id: str) -> deque[float] | None:
        recent = self._failures.get(login_id)
        if recent is None:
            return None
        cutoff = time.monotonic() - WINDOW_SECONDS
        while recent and recent[0] <= cutoff:
            recent.popleft()
        if not recent:
            del self._failures[login_id]
            return None
        return recent


login_throttle = LoginThrottle()
