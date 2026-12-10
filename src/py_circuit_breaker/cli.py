"""CLI simulation for py-circuit-breaker."""

from __future__ import annotations

import argparse
import asyncio
import json

from . import __version__
from .core import CircuitBreaker, CircuitOpenError


def build_parser():
    p = argparse.ArgumentParser(
        prog="py-circuit-breaker",
        description="Simulate an async circuit breaker against a flaky function.",
    )
    p.add_argument("--failures", type=int, default=3, help="number of initial failing calls")
    p.add_argument("--successes", type=int, default=1, help="number of calls after failures")
    p.add_argument("--failure-threshold", type=int, default=2)
    p.add_argument("--recovery-timeout", type=float, default=30.0)
    p.add_argument("--json", action="store_true")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    breaker = CircuitBreaker(
        "demo",
        failure_threshold=args.failure_threshold,
        recovery_timeout=args.recovery_timeout,
    )
    attempts = {"n": 0}

    async def flaky():
        attempts["n"] += 1
        if attempts["n"] <= args.failures:
            raise RuntimeError("upstream unavailable")
        return "ok"

    async def run():
        outcomes = []
        for _ in range(args.failures + args.successes):
            try:
                value = await breaker.call(flaky)
                outcomes.append({"result": value, "state": breaker.state.value})
            except CircuitOpenError as exc:
                outcomes.append(
                    {
                        "result": "rejected",
                        "state": breaker.state.value,
                        "retry_after": exc.retry_after,
                    }
                )
            except RuntimeError as exc:
                outcomes.append({"result": f"error: {exc}", "state": breaker.state.value})
        return outcomes

    outcomes = asyncio.run(run())
    if args.json:
        print(json.dumps({"outcomes": outcomes, "metrics": breaker.metrics().to_dict()}))
    else:
        for outcome in outcomes:
            print(outcome)
        print(breaker.metrics())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
