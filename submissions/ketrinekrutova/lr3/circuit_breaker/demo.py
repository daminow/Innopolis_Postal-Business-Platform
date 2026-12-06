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

    async def fail_three_times(self):
        self.shipments.response = "failure"
        for _ in range(3):
            with self.assertRaises(UpstreamUnavailable):
                await self.breaker.call(self.shipments.lookup)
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

        breaker = CircuitBreaker(threshold=1)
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

    async def test_business_rejection_breaks_failure_streak(self):
        for response in ("failure", "failure", "missing", "failure"):
            self.shipments.response = response
            expected = RequestRejected if response == "missing" else UpstreamUnavailable
            with self.assertRaises(expected):
                await self.breaker.call(self.shipments.lookup)
        self.assertIs(self.breaker.state, State.CLOSED)

    async def test_probe_timeout(self):
        breaker = CircuitBreaker(threshold=1, timeout=0.01, clock=self.shipments.clock)
        with self.assertRaises(UpstreamUnavailable):
            await breaker.call(self.shipments.lookup)
        self.shipments.now = 5
        with self.assertRaises(UpstreamUnavailable):
            await breaker.call(asyncio.Event().wait)
        self.assertIs(breaker.state, State.OPEN)


if __name__ == "__main__":
    unittest.main(verbosity=2)
