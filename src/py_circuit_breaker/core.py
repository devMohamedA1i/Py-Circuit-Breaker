"""Async circuit breaker with half-open probing."""

from __future__ import annotations

import asyncio
import functools
import time
from dataclasses import dataclass
from enum import StrEnum


class CircuitState(StrEnum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitOpenError(RuntimeError):
    def __init__(self, breaker_name, retry_after):
        super().__init__(f"circuit {breaker_name} is open")
        self.breaker_name = breaker_name
        self.retry_after = retry_after


@dataclass(frozen=True, slots=True)
class CircuitMetrics:
    state: str
    successes: int
    failures: int
    rejected: int
    consecutive_failures: int
    opened_at: float | None = None

    def to_dict(self):
        return {
            "state": self.state,
            "successes": self.successes,
            "failures": self.failures,
            "rejected": self.rejected,
            "consecutive_failures": self.consecutive_failures,
            "opened_at": self.opened_at,
        }


class CircuitBreaker:
    def __init__(
        self,
        name="breaker",
        failure_threshold=5,
        recovery_timeout=30.0,
        success_threshold=1,
        half_open_max_calls=1,
        clock=time.monotonic,
        expected_exceptions=(Exception,),
    ):
        if failure_threshold < 1 or success_threshold < 1 or half_open_max_calls < 1:
            raise ValueError("thresholds must be positive")
        if recovery_timeout < 0:
            raise ValueError("recovery_timeout must not be negative")
        self.name = name
        self.failure_threshold = int(failure_threshold)
        self.recovery_timeout = float(recovery_timeout)
        self.success_threshold = int(success_threshold)
        self.half_open_max_calls = int(half_open_max_calls)
        self.clock = clock
        self.expected_exceptions = tuple(expected_exceptions)
        self._state = CircuitState.CLOSED
        self._consecutive_failures = 0
        self._half_open_successes = 0
        self._half_open_in_flight = 0
        self._opened_at = None
        self._successes = 0
        self._failures = 0
        self._rejected = 0
        self._lock = asyncio.Lock()

    @property
    def state(self):
        self._maybe_half_open()
        return self._state

    def _maybe_half_open(self):
        if self._state != CircuitState.OPEN or self._opened_at is None:
            return
        if self.clock() - self._opened_at >= self.recovery_timeout:
            self._state = CircuitState.HALF_OPEN
            self._half_open_successes = 0
            self._half_open_in_flight = 0

    async def call(self, func, *args, **kwargs):
        async with self._lock:
            self._maybe_half_open()
            if self._state is CircuitState.OPEN:
                self._rejected += 1
                retry_after = max(
                    0.0, self.recovery_timeout - (self.clock() - (self._opened_at or 0))
                )
                raise CircuitOpenError(self.name, retry_after)
            if self._state is CircuitState.HALF_OPEN:
                if self._half_open_in_flight >= self.half_open_max_calls:
                    self._rejected += 1
                    raise CircuitOpenError(self.name, 0.0)
                self._half_open_in_flight += 1
        try:
            result = await func(*args, **kwargs)
        except self.expected_exceptions:
            await self._record_failure()
            raise
        await self._record_success()
        return result

    async def _record_success(self):
        async with self._lock:
            self._successes += 1
            self._consecutive_failures = 0
            if self._state is CircuitState.HALF_OPEN:
                self._half_open_in_flight = max(0, self._half_open_in_flight - 1)
                self._half_open_successes += 1
                if self._half_open_successes >= self.success_threshold:
                    self._state = CircuitState.CLOSED
                    self._opened_at = None
                    self._half_open_successes = 0

    async def _record_failure(self):
        async with self._lock:
            self._failures += 1
            self._consecutive_failures += 1
            if self._state is CircuitState.HALF_OPEN:
                self._half_open_in_flight = max(0, self._half_open_in_flight - 1)
                self._open()
            elif self._consecutive_failures >= self.failure_threshold:
                self._open()

    def _open(self):
        self._state = CircuitState.OPEN
        self._opened_at = self.clock()
        self._half_open_successes = 0

    def __call__(self, func):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            return await self.call(func, *args, **kwargs)

        return wrapper

    def metrics(self):
        self._maybe_half_open()
        return CircuitMetrics(
            state=self._state.value,
            successes=self._successes,
            failures=self._failures,
            rejected=self._rejected,
            consecutive_failures=self._consecutive_failures,
            opened_at=self._opened_at,
        )

    def reset(self):
        self._state = CircuitState.CLOSED
        self._consecutive_failures = 0
        self._half_open_successes = 0
        self._half_open_in_flight = 0
        self._opened_at = None
        self._successes = 0
        self._failures = 0
        self._rejected = 0
