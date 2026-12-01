"""`Clock` port: the system clock (ARCH-27, local runtime)."""

from __future__ import annotations

import time
from datetime import UTC, datetime


class SystemClock:
    """`Clock` port implementation: real time and `time.sleep` (local runtime)."""

    def now(self) -> datetime:
        return datetime.now(UTC)

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)
