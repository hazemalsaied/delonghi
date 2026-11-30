"""`Clock` port: current time and waiting (ARCH-27).

The core never calls `datetime.now()` nor `time.sleep()`: retry back-off (STEP-08)
waits through the clock, so tests run instantly with `FakeClock`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol, runtime_checkable


@runtime_checkable
class Clock(Protocol):
    def now(self) -> datetime:
        """Timezone-aware current time."""
        ...

    def sleep(self, seconds: float) -> None:
        """Wait `seconds` (retry back-off, STEP-08). The system adapter uses `time.sleep`."""
        ...
