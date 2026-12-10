# py-circuit-breaker

Zero-dependency async circuit breaker decorator with closed/open/half-open probing, configurable failure thresholds, and metrics.

Built in Python for FastAPI and modern backend engineering—production-ready, async-friendly, and tested offline without external services.

## Problem

When a dependency fails, callers that keep hammering it waste time and make outages worse. This breaker fails fast while a dependency is unhealthy, probes it after a recovery window, and closes only after successful calls.

## Quickstart

1. Install:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

2. Simulate failures:

```bash
py-circuit-breaker --failures 3 --successes 2 --failure-threshold 2 --json
```

3. Use it in code:

```python
breaker = CircuitBreaker(failure_threshold=3, recovery_timeout=30)


@breaker
async def fetch():
    return await client.get("/data")
```

## Architecture

The breaker tracks consecutive failures under an asyncio lock. At the failure threshold it opens and rejects calls with `CircuitOpenError`. After `recovery_timeout`, one or more half-open probes run; success closes the breaker and failure reopens it. Metrics expose state, successes, failures, rejections, and open time.

## Usage

```python
import asyncio
from py_circuit_breaker import CircuitBreaker

breaker = CircuitBreaker(failure_threshold=2, recovery_timeout=10)


async def main():
    return await breaker.call(fetch_data)
```

CLI flags: `--failures`, `--successes`, `--failure-threshold`, `--recovery-timeout`, and `--json`.

## License

Apache-2.0. See [LICENSE](LICENSE).
