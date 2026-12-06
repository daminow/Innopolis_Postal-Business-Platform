"""Размыкатель для чтения операций по возвратному ШПИ."""
from collections import deque
from math import ceil
from threading import Lock
from time import monotonic


class TrackingUnavailable(Exception):
    """Адаптер переводит сюда тайм-аут и временный отказ отслеживания."""


class CircuitOpen(Exception):
    def __init__(self, seconds):
        self.retry_after = max(1, ceil(seconds))
        super().__init__(f"CIRCUIT_OPEN, Retry-After={self.retry_after}")


class CircuitBreaker:
    def __init__(self, clock=monotonic, window=60, minimum=10, threshold=0.5,
                 pause=30, max_pause=120, probe_timeout=5):
        if not (window > 0 and minimum >= 1 and 0 < threshold <= 1
                and 0 < pause <= max_pause and probe_timeout > 0):
            raise ValueError("Неверные параметры размыкателя")
        self.clock = clock
        self.window = window
        self.minimum = minimum
        self.threshold = threshold
        self.pause = self.delay = pause
        self.max_pause = max_pause
        self.probe_timeout = probe_timeout
        self.history = deque()
        self.state = "CLOSED"
        self.deadline = 0
        self.generation = 0
        self.lock = Lock()

    def _open(self, now, failed_probe):
        if failed_probe:
            self.delay = min(self.max_pause, self.delay * 2)
        self.state = "OPEN"
        self.deadline = now + self.delay
        self.generation += 1
        self.history.clear()

    def call(self, operation, *args):
        with self.lock:
            now = self.clock()
            if self.state == "HALF_OPEN" and now >= self.deadline:
                self._open(now, failed_probe=True)
            if self.state != "CLOSED":
                if now < self.deadline:
                    raise CircuitOpen(self.deadline - now)
                self.state = "HALF_OPEN"
                self.deadline = now + self.probe_timeout
            generation = self.generation
        try:
            result = operation(*args)
        except TrackingUnavailable:
            self._finish(generation, False)
            raise
        except Exception:
            self._finish(generation, None)
            raise
        if not self._finish(generation, True):
            raise TrackingUnavailable("Истёк срок пробного вызова")
        return result

    def _finish(self, generation, success):
        with self.lock:
            now = self.clock()
            if generation != self.generation:
                return False
            if self.state == "HALF_OPEN":
                if now >= self.deadline or success is False:
                    self._open(now, failed_probe=True)
                    return False
                if success is None:
                    self._open(now, failed_probe=False)
                else:
                    self.state = "CLOSED"
                    self.delay = self.pause
                    self.generation += 1
                return True
            if success is not None:
                self.history.append((now, success))
                while self.history and self.history[0][0] < now - self.window:
                    self.history.popleft()
                failures = sum(not ok for _, ok in self.history)
                if len(self.history) >= self.minimum and failures / len(self.history) >= self.threshold:
                    self._open(now, failed_probe=False)
            return True
