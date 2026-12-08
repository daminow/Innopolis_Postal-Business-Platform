"""Run with python demo.py. No network or sleeping is needed."""

from threading import Event, Thread
import unittest

from breaker import (
    CircuitBreaker, CircuitOpenError, RequestError, ServiceTimeout, ServiceUnavailable,
)


class FakeClock:
    def __init__(self):
        self.seconds = 0.0

    def __call__(self):
        return self.seconds

    def advance(self, seconds):
        self.seconds += seconds


class FakeRegistration:
    def __init__(self):
        self.down = False
        self.calls = 0

    def register(self, barcode):
        self.calls += 1
        if len(barcode) != 14 or not barcode.isascii() or not barcode.isdigit():
            raise RequestError("INVALID_BARCODE")
        if self.down:
            raise ServiceUnavailable("REGISTRATION_UNAVAILABLE")
        return "R42"


GOOD = "12345678901234"


class BreakerDemo(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.service = FakeRegistration()
        self.breaker = CircuitBreaker(
            window_seconds=60, failure_rate_threshold=0.5, minimum_calls=4,
            open_seconds=10, max_open_seconds=60, probe_timeout=6, clock=self.clock,
        )

    def open_chain(self):
        self.service.down = True
        for _ in range(4):
            with self.assertRaises(ServiceUnavailable):
                self.breaker.call(self.service.register, GOOD)
        self.assertEqual(self.breaker.state, CircuitBreaker.OPEN)

    def test_outage_and_fast_rejection(self):
        """1. Consecutive failures open the circuit and block calls."""
        self.open_chain()
        before = self.service.calls
        with self.assertRaises(CircuitOpenError) as failure:
            self.breaker.call(self.service.register, GOOD)
        self.assertEqual(failure.exception.retry_after, 10)
        self.assertEqual(self.service.calls, before)

    def test_failed_probe_doubles_pause_up_to_limit(self):
        """2. A failed trial reopens the circuit and increases the delay."""
        self.open_chain()
        for pause, next_pause in [(10, 20), (20, 40), (40, 60), (60, 60)]:
            self.clock.advance(pause)
            self.assertEqual(self.breaker.state, CircuitBreaker.HALF_OPEN)
            with self.assertRaises(ServiceUnavailable):
                self.breaker.call(self.service.register, GOOD)
            with self.assertRaises(CircuitOpenError) as failure:
                self.breaker.call(self.service.register, GOOD)
            self.assertEqual(failure.exception.retry_after, next_pause)

    def test_successful_probe_closes_and_clears_the_window(self):
        """3. A healthy trial closes the circuit with a fresh window."""
        self.open_chain()
        self.clock.advance(10)
        self.service.down = False
        self.assertEqual(self.breaker.state, CircuitBreaker.HALF_OPEN)
        self.assertEqual(self.breaker.call(self.service.register, GOOD), "R42")
        self.assertEqual(self.breaker.state, CircuitBreaker.CLOSED)
        self.service.down = True
        with self.assertRaises(ServiceUnavailable):
            self.breaker.call(self.service.register, GOOD)
        self.assertEqual(self.breaker.state, CircuitBreaker.CLOSED)

    def test_request_errors_do_not_change_health(self):
        for _ in range(6):
            with self.assertRaises(RequestError):
                self.breaker.call(self.service.register, "bad")
        self.assertEqual(self.breaker.state, CircuitBreaker.CLOSED)
        self.open_chain()
        self.clock.advance(10)
        with self.assertRaises(RequestError):
            self.breaker.call(self.service.register, "bad")
        self.assertEqual(self.breaker.state, CircuitBreaker.HALF_OPEN)
        self.service.down = False
        self.assertEqual(self.breaker.call(self.service.register, GOOD), "R42")

    def test_only_one_trial_and_late_result_does_not_close(self):
        self.open_chain()
        self.clock.advance(10)
        started = Event()
        release = Event()
        outcomes = []

        def delayed_probe():
            started.set()
            release.wait(2)
            return "R42"

        def worker():
            try:
                outcomes.append(self.breaker.call(delayed_probe))
            except ServiceTimeout as failure:
                outcomes.append(failure)

        thread = Thread(target=worker)
        thread.start()
        try:
            self.assertTrue(started.wait(2))
            with self.assertRaises(CircuitOpenError) as failure:
                self.breaker.call(self.service.register, GOOD)
            self.assertEqual(failure.exception.retry_after, 6)
            self.clock.advance(6)
            self.assertEqual(self.breaker.state, CircuitBreaker.OPEN)
        finally:
            release.set()
            thread.join(2)
        self.assertEqual(len(outcomes), 1)
        self.assertIsInstance(outcomes[0], ServiceTimeout)
        self.assertEqual(self.breaker.state, CircuitBreaker.OPEN)


if __name__ == "__main__":
    unittest.main(verbosity=2)
