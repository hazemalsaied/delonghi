"""`EventPublisher` port: events logged locally (ARCH-28, EVT-01, DEC-14's local counterpart)."""

from __future__ import annotations

import logging

from delonghi.core.ports.events import Event

_LOGGER = logging.getLogger("delonghi.events")


class LogEventPublisher:
    """`EventPublisher` port implementation: logs the event, local runtime only."""

    def publish(self, event: Event) -> None:
        _LOGGER.info("%s", event.model_dump_json())
