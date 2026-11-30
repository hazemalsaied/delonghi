"""Retry with exponential back-off for provider calls (STEP-08).

Used by `LLMProvider`, `VisionProvider` and `MetadataSource` adapters around their
network calls. Waits go through the `Clock` port. Only transient errors are retried:
a validation error or a bug fails at once.
"""

from __future__ import annotations

from collections.abc import Callable

from delonghi.core.config import RetriesConfig
from delonghi.core.errors import TransientError
from delonghi.core.ports import Clock

TRANSIENT_ERRORS: tuple[type[BaseException], ...] = (TransientError, ConnectionError, TimeoutError)


def backoff_delay(retries: RetriesConfig, failed_attempt: int) -> float:
    """Wait after the `failed_attempt`-th failure (1-based); the last delay repeats."""
    delays = retries.backoff_seconds
    if not delays:
        return 0.0
    return float(delays[min(failed_attempt, len(delays)) - 1])


def call_with_retry[T](
    fn: Callable[[], T],
    *,
    retries: RetriesConfig,
    clock: Clock,
    retry_on: tuple[type[BaseException], ...] = TRANSIENT_ERRORS,
) -> T:
    """Call `fn` up to `retries.max_attempts` times. The last error is re-raised."""
    attempt = 1
    while True:
        try:
            return fn()
        except retry_on:
            if attempt >= retries.max_attempts:
                raise
            clock.sleep(backoff_delay(retries, attempt))
            attempt += 1
