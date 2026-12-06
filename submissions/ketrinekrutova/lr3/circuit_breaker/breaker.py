"""Async circuit breaker for the source shipment lookup in one event loop."""

import asyncio
import math
from collections import deque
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
        self,
        *,
        window=30,
        failure_threshold=0.5,
        min_calls=3,
        pause=5,
        max_pause=30,
        timeout=2,
        clock=monotonic,
    ):
        if (
            not 0 < window < math.inf
            or not 0 < failure_threshold <= 1
            or type(min_calls) is not int
            or min_calls < 1
            or not 0 < timeout <= pause <= max_pause
        ):
            raise ValueError("Invalid circuit breaker configuration")
        self.state = State.CLOSED
        self._clock = clock
        self._window = window
        self._failure_threshold = failure_threshold
        self._min_calls = min_calls
        self._base_pause = self._pause = pause
        self._max_pause = max_pause
        self._timeout = timeout
        self._until = 0
        self._outcomes = deque()
        self._failures = 0
        self._generation = 0

    def _open(self, failed_probe):
        if failed_probe:
            self._pause = min(self._max_pause, self._pause * 2)
        self._until = self._clock() + self._pause
        self.state = State.OPEN
        self._generation += 1
        self._outcomes.clear()
        self._failures = 0

    def _record_outcome(self, *, failed, probe, generation):
        if generation != self._generation:
            return
        if probe:
            if failed:
                self._open(failed_probe=True)
            else:
                self.state = State.CLOSED
                self._pause = self._base_pause
                self._generation += 1
            return

        finished_at = self._clock()
        cutoff = finished_at - self._window
        while self._outcomes and self._outcomes[0][0] <= cutoff:
            _, expired_failure = self._outcomes.popleft()
            self._failures -= expired_failure

        self._outcomes.append((finished_at, failed))
        self._failures += failed
        calls = len(self._outcomes)
        if calls >= self._min_calls and self._failures / calls >= self._failure_threshold:
            self._open(failed_probe=False)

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
            if probe:
                self._record_outcome(failed=False, probe=probe, generation=generation)
            raise
        except (UpstreamUnavailable, ConnectionError, TimeoutError) as error:
            self._record_outcome(failed=True, probe=probe, generation=generation)
            raise UpstreamUnavailable() from error
        except BaseException:
            if probe:
                self._open(failed_probe=False)
            raise
        else:
            self._record_outcome(failed=False, probe=probe, generation=generation)
            return result
