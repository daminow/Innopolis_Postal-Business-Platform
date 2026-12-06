"""Async circuit breaker for the source shipment lookup in one event loop."""

import asyncio
import math
from enum import Enum
from time import monotonic


class State(Enum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class UpstreamUnavailable(Exception):
    """Transport failure, timeout or upstream 5xx."""

    code = "SHIPMENT_LOOKUP_UNAVAILABLE"
    status = 502


class RequestRejected(Exception):
    """A valid business response from the upstream."""

    code = "NOT_FOUND"
    status = 404


class CircuitOpen(Exception):
    code = "SHIPMENT_CIRCUIT_OPEN"
    status = 503

    def __init__(self, retry_after):
        self.retry_after = max(1, math.ceil(retry_after))
        super().__init__(f"Retry-After: {self.retry_after}")


class CircuitBreaker:
    def __init__(
        self, *, threshold=3, pause=5, max_pause=30, timeout=2, clock=monotonic
    ):
        if threshold < 1 or not 0 < timeout <= pause <= max_pause:
            raise ValueError("Invalid circuit breaker configuration")
        self.state = State.CLOSED
        self._clock = clock
        self._threshold = threshold
        self._base_pause = self._pause = pause
        self._max_pause = max_pause
        self._timeout = timeout
        self._until = 0
        self._failures = 0
        self._generation = 0

    def _open(self, failed_probe):
        if failed_probe:
            self._pause = min(self._max_pause, self._pause * 2)
        self._until = self._clock() + self._pause
        self.state = State.OPEN
        self._generation += 1

    def _close(self, probe):
        self._failures = 0
        if probe:
            self.state = State.CLOSED
            self._pause = self._base_pause
            self._generation += 1

    async def call(self, operation, *args):
        now = self._clock()
        if self.state is State.HALF_OPEN or (
            self.state is State.OPEN and now < self._until
        ):
            raise CircuitOpen(self._until - now)

        probe = self.state is State.OPEN
        if probe:
            self.state = State.HALF_OPEN
            self._until = now + self._timeout
        generation = self._generation

        try:
            async with asyncio.timeout(self._timeout):
                result = await operation(*args)
            if self._clock() - now >= self._timeout:
                raise TimeoutError
        except RequestRejected:
            if generation == self._generation:
                self._close(probe)
            raise
        except (UpstreamUnavailable, ConnectionError, TimeoutError) as error:
            if generation == self._generation:
                self._failures += 1
                if probe or self._failures >= self._threshold:
                    self._open(probe)
            raise UpstreamUnavailable() from error
        except BaseException:
            if probe:
                self._open(False)
            raise
        else:
            if generation == self._generation:
                self._close(probe)
            return result
