"""Circuit breaker for return registration, using a monotonic clock."""

from collections import deque
from math import ceil, isfinite
from threading import Lock
from time import monotonic


class ServiceError(Exception):
    """A downstream outage or timeout."""


class ServiceUnavailable(ServiceError):
    pass


class ServiceTimeout(ServiceError):
    pass


class RequestError(Exception):
    """A rejected request that says nothing about service health."""


class CircuitOpenError(Exception):
    """The operation cannot be attempted now."""

    def __init__(self, retry_after: float):
        self.retry_after = max(1, ceil(retry_after))
        super().__init__(f"Повторите через {self.retry_after} с")


class CircuitBreaker:
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"

    def __init__(self, *, window_seconds, failure_rate_threshold, minimum_calls,
                 open_seconds, max_open_seconds, probe_timeout, clock=monotonic):
        durations = (window_seconds, open_seconds, max_open_seconds, probe_timeout)
        if not all(isfinite(value) and value > 0 for value in durations):
            raise ValueError("Durations must be positive and finite")
        if not isinstance(minimum_calls, int) or minimum_calls < 1:
            raise ValueError("minimum_calls must be a positive integer")
        if not 0 < failure_rate_threshold <= 1 or max_open_seconds < open_seconds:
            raise ValueError("Invalid threshold or cooldown limit")
        self._window = window_seconds
        self._threshold = failure_rate_threshold
        self._minimum_calls = minimum_calls
        self._base_pause = open_seconds
        self._max_pause = max_open_seconds
        self._probe_timeout = probe_timeout
        self._clock = clock
        self._lock = Lock()
        self._state = self.CLOSED
        self._pause = open_seconds
        self._eligible_at = 0.0
        self._probe_deadline = 0.0
        self._probe_active = False
        self._generation = 0
        self._events = deque()

    @property
    def state(self):
        with self._lock:
            self._refresh(self._clock())
            return self._state

    def _open(self, now, *, after_probe):
        if after_probe:
            self._pause = min(2 * self._pause, self._max_pause)
        self._state = self.OPEN
        self._eligible_at = now + self._pause
        self._probe_active = False
        self._generation += 1

    def _refresh(self, now):
        if self._state == self.HALF_OPEN and now >= self._probe_deadline:
            self._open(self._probe_deadline, after_probe=True)
        if self._state == self.OPEN and now >= self._eligible_at:
            self._state = self.HALF_OPEN
            self._probe_deadline = now + self._probe_timeout

    def _admit(self):
        with self._lock:
            now = self._clock()
            self._refresh(now)
            if self._state == self.OPEN:
                raise CircuitOpenError(self._eligible_at - now)
            probe = self._state == self.HALF_OPEN
            if probe and self._probe_active:
                raise CircuitOpenError(self._probe_deadline - now)
            if probe:
                self._probe_active = True
            return self._generation, probe

    def _record(self, admission, failed):
        generation, probe = admission
        with self._lock:
            now = self._clock()
            self._refresh(now)
            if generation != self._generation:
                return False
            if probe:
                self._probe_active = False
                if failed is True:
                    self._open(now, after_probe=True)
                elif failed is False:
                    self._events.clear()
                    self._pause = self._base_pause
                    self._state = self.CLOSED
                    self._generation += 1
            elif failed is not None:
                self._events.append((now, failed))
                while self._events and self._events[0][0] < now - self._window:
                    self._events.popleft()
                count = len(self._events)
                if count >= self._minimum_calls:
                    failures = sum(was_failure for _, was_failure in self._events)
                    if failures / count >= self._threshold:
                        self._open(now, after_probe=False)
            return True

    def call(self, operation, *args, **kwargs):
        admission = self._admit()
        try:
            result = operation(*args, **kwargs)
        except ServiceError:
            self._record(admission, True)
            raise
        except BaseException:
            # Release a probe slot on cancellation and on errors unrelated to health.
            self._record(admission, None)
            raise
        recorded = self._record(admission, False)
        if admission[1] and not recorded:
            raise ServiceTimeout("Результат пробы пришёл после её срока; нужна сверка")
        return result
