import asyncio

import pytest

from py_circuit_breaker import CircuitBreaker, CircuitOpenError, CircuitState
from py_circuit_breaker.cli import build_parser


def test_opens_after_threshold_and_recovers():
    async def scenario():
        clock = {"now": 0.0}
        breaker = CircuitBreaker(
            failure_threshold=2, recovery_timeout=10, clock=lambda: clock["now"]
        )
        calls = {"n": 0}

        async def flaky():
            calls["n"] += 1
            if calls["n"] <= 2:
                raise RuntimeError("down")
            return "ok"

        for _ in range(2):
            with pytest.raises(RuntimeError):
                await breaker.call(flaky)
        assert breaker.state is CircuitState.OPEN
        with pytest.raises(CircuitOpenError):
            await breaker.call(flaky)
        assert calls["n"] == 2
        clock["now"] += 11
        assert (await breaker.call(flaky)) == "ok"
        assert breaker.state is CircuitState.CLOSED

    asyncio.run(scenario())


def test_decorator_and_metrics():
    async def scenario():
        breaker = CircuitBreaker(failure_threshold=1, recovery_timeout=100)

        @breaker
        async def good():
            return 3

        assert await good() == 3
        metrics = breaker.metrics()
        assert metrics.successes == 1
        assert metrics.to_dict()["state"] == "closed"

    asyncio.run(scenario())


def test_half_open_failure_reopens():
    async def scenario():
        clock = {"now": 0.0}
        breaker = CircuitBreaker(
            failure_threshold=1, recovery_timeout=5, clock=lambda: clock["now"]
        )

        async def bad():
            raise RuntimeError("no")

        with pytest.raises(RuntimeError):
            await breaker.call(bad)
        clock["now"] += 6
        with pytest.raises(RuntimeError):
            await breaker.call(bad)
        assert breaker.state is CircuitState.OPEN

    asyncio.run(scenario())


def test_unexpected_exception_not_counted():
    async def scenario():
        breaker = CircuitBreaker(failure_threshold=1, expected_exceptions=(ValueError,))

        async def bad():
            raise RuntimeError("bug")

        with pytest.raises(RuntimeError):
            await breaker.call(bad)
        assert breaker.metrics().failures == 0
        assert breaker.state is CircuitState.CLOSED

    asyncio.run(scenario())


def test_cli_defaults():
    args = build_parser().parse_args([])
    assert args.failures == 3
    assert args.failure_threshold == 2
