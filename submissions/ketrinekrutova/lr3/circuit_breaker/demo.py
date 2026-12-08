import asyncio
import unittest

from breaker import (
    CircuitBreaker, CircuitOpen, RequestRejected, State, UpstreamUnavailable,
)


class FakeShipments:
    now = 0
    calls = 0
    response = "failure"

    def clock(self):
        return self.now

    async def lookup(self):
        self.calls += 1
        if self.response == "failure":
            raise UpstreamUnavailable
        if self.response == "missing":
            raise RequestRejected
        return "found"


class CircuitScenarios(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.shipments = FakeShipments()
        self.breaker = CircuitBreaker(clock=self.shipments.clock)

    async def fail_lookup(self):
        self.shipments.response = "failure"
        with self.assertRaises(UpstreamUnavailable):
            await self.breaker.call(self.shipments.lookup)

    async def fail_three_times(self):
        for _ in range(3):
            await self.fail_lookup()
        self.assertIs(self.breaker.state, State.OPEN)

    async def test_opens_and_skips_upstream(self):
        await self.fail_three_times()
        with self.assertRaises(CircuitOpen) as error:
            await self.breaker.call(self.shipments.lookup)
        self.assertEqual(error.exception.retry_after, 5)
        self.assertEqual(self.shipments.calls, 3)

    async def test_connection_reset_counts_as_upstream_failure(self):
        async def reset_connection():
            raise ConnectionResetError

        breaker = CircuitBreaker(min_calls=1)
        with self.assertRaises(UpstreamUnavailable) as error:
            await breaker.call(reset_connection)
        self.assertEqual(error.exception.status, 502)
        self.assertIs(breaker.state, State.OPEN)
        with self.assertRaises(CircuitOpen) as error:
            await breaker.call(reset_connection)
        self.assertEqual(error.exception.status, 503)

    async def test_failed_probe_doubles_pause_then_recovers(self):
        await self.fail_three_times()
        self.shipments.now = 5

        async def probe():
            self.assertIs(self.breaker.state, State.HALF_OPEN)
            with self.assertRaises(CircuitOpen):
                await self.breaker.call(self.shipments.lookup)
            return await self.shipments.lookup()

        with self.assertRaises(UpstreamUnavailable):
            await self.breaker.call(probe)
        with self.assertRaises(CircuitOpen) as error:
            await self.breaker.call(self.shipments.lookup)
        self.assertEqual(error.exception.retry_after, 10)
        self.assertEqual(self.shipments.calls, 4)
        self.shipments.now = 15
        self.shipments.response = "ok"
        self.assertEqual(await self.breaker.call(probe), "found")
        self.assertIs(self.breaker.state, State.CLOSED)
        await self.fail_three_times()
        with self.assertRaises(CircuitOpen) as error:
            await self.breaker.call(self.shipments.lookup)
        self.assertEqual(error.exception.retry_after, 5)

    async def test_business_rejections_are_excluded_from_the_sample(self):
        await self.fail_lookup()
        await self.fail_lookup()
        self.shipments.response = "missing"
        for _ in range(2):
            with self.assertRaises(RequestRejected):
                await self.breaker.call(self.shipments.lookup)
            self.assertIs(self.breaker.state, State.CLOSED)
        self.shipments.response = "ok"
        self.assertEqual(await self.breaker.call(self.shipments.lookup), "found")
        self.assertIs(self.breaker.state, State.OPEN)

    async def test_business_rejection_can_close_half_open_probe(self):
        await self.fail_three_times()
        self.shipments.now = 5
        self.shipments.response = "missing"
        with self.assertRaises(RequestRejected):
            await self.breaker.call(self.shipments.lookup)
        self.assertIs(self.breaker.state, State.CLOSED)
        await self.fail_three_times()

    async def test_failure_rate_counts_nonconsecutive_failures(self):
        self.breaker = CircuitBreaker(
            failure_threshold=0.6, min_calls=4, clock=self.shipments.clock
        )
        await self.fail_lookup()
        self.shipments.response = "ok"
        for _ in range(2):
            await self.breaker.call(self.shipments.lookup)

        await self.fail_lookup()
        self.assertIs(self.breaker.state, State.CLOSED)
        await self.fail_lookup()
        self.assertIs(self.breaker.state, State.OPEN)

    async def test_waits_for_minimum_sample_even_if_every_call_fails(self):
        self.breaker = CircuitBreaker(
            failure_threshold=1, min_calls=4, clock=self.shipments.clock
        )
        for _ in range(3):
            await self.fail_lookup()
            self.assertIs(self.breaker.state, State.CLOSED)
        await self.fail_lookup()
        self.assertIs(self.breaker.state, State.OPEN)

    async def test_sliding_window_expires_only_the_oldest_failure(self):
        self.breaker = CircuitBreaker(window=10, clock=self.shipments.clock)
        await self.fail_lookup()
        self.shipments.now = 1
        await self.fail_lookup()

        self.shipments.response = "ok"
        self.shipments.now = 10
        await self.breaker.call(self.shipments.lookup)
        self.assertIs(self.breaker.state, State.CLOSED)
        self.shipments.now = 10.5
        await self.breaker.call(self.shipments.lookup)
        self.assertIs(self.breaker.state, State.CLOSED)

        self.shipments.now = 10.75
        await self.fail_lookup()
        self.assertIs(self.breaker.state, State.OPEN)

    async def test_sliding_window_also_expires_successes(self):
        self.breaker = CircuitBreaker(window=10, clock=self.shipments.clock)
        self.shipments.response = "ok"
        for _ in range(4):
            await self.breaker.call(self.shipments.lookup)
        self.shipments.now = 10
        for _ in range(2):
            await self.fail_lookup()
            self.assertIs(self.breaker.state, State.CLOSED)
        await self.fail_lookup()
        self.assertIs(self.breaker.state, State.OPEN)

    async def test_old_in_flight_failure_is_ignored_after_recovery(self):
        started = asyncio.Event()
        finish = asyncio.Event()

        async def late_failure():
            started.set()
            await finish.wait()
            raise UpstreamUnavailable

        old_call = asyncio.create_task(self.breaker.call(late_failure))
        await started.wait()
        await self.fail_three_times()
        self.shipments.now = 5
        self.shipments.response = "ok"
        self.assertEqual(await self.breaker.call(self.shipments.lookup), "found")
        finish.set()
        with self.assertRaises(UpstreamUnavailable):
            await old_call

        for _ in range(2):
            await self.fail_lookup()
            self.assertIs(self.breaker.state, State.CLOSED)
        await self.fail_lookup()
        self.assertIs(self.breaker.state, State.OPEN)

    async def test_failed_probe_backoff_is_capped(self):
        await self.fail_three_times()
        self.shipments.now = 5
        for pause in (10, 20, 30, 30):
            await self.fail_lookup()
            with self.assertRaises(CircuitOpen) as error:
                await self.breaker.call(self.shipments.lookup)
            self.assertEqual(error.exception.retry_after, pause)
            self.shipments.now += pause

    async def test_probe_timeout(self):
        breaker = CircuitBreaker(min_calls=1, timeout=0.01, clock=self.shipments.clock)
        with self.assertRaises(UpstreamUnavailable):
            await breaker.call(self.shipments.lookup)
        self.shipments.now = 5
        with self.assertRaises(UpstreamUnavailable):
            await breaker.call(asyncio.Event().wait)
        self.assertIs(breaker.state, State.OPEN)

    def test_invalid_window_configuration(self):
        for options in (
            {"window": 0},
            {"window": float("inf")},
            {"failure_threshold": 0},
            {"failure_threshold": 1.1},
            {"min_calls": 0},
            {"min_calls": 1.5},
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                CircuitBreaker(**options)


if __name__ == "__main__":
    unittest.main(verbosity=2)
