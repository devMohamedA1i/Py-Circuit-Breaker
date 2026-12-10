"""Zero-dependency async circuit breaker."""

from .core import CircuitBreaker, CircuitMetrics, CircuitOpenError, CircuitState

__version__ = "0.1.0"
__all__ = ["CircuitBreaker", "CircuitMetrics", "CircuitOpenError", "CircuitState"]
