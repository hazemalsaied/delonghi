"""Event names and the `book.ingested`/`book.updated` payload (EVT-01, P13-08, §15).

`Event` (`delonghi.core.ports.events`) already carries the required envelope fields
(`event`, `schema_version`, `slug`, `version`, `timestamp`, `payload`, EVT-01); this
module only fixes P13's two event names and their payload shape.
"""

from __future__ import annotations

from typing import cast

from pydantic import JsonValue

from delonghi.core.ports.clock import Clock
from delonghi.core.ports.events import Event, EventPublisher

BOOK_INGESTED = "book.ingested"
BOOK_UPDATED = "book.updated"

# The other event names of §15, published by the API (ARCH-40) and the worker.
INGESTION_REQUESTED = "ingestion.requested"
STEP_COMPLETED = "step.completed"
ANALYSIS_COMPLETED = "analysis.completed"
ANALYSIS_VALIDATED = "analysis.validated"
GENERATION_REQUESTED = "generation.requested"


def publish_book_event(
    publisher: EventPublisher,
    clock: Clock,
    *,
    slug: str,
    version: int,
    book_uri: str,
    chunks_uri: str | None,
    languages: list[str],
    changed: list[str],
) -> None:
    """P13-08: `book.ingested` for the first version, `book.updated` otherwise."""
    payload: dict[str, JsonValue]
    if version == 1:
        event, payload = (
            BOOK_INGESTED,
            {
                "book_uri": book_uri,
                "chunks_uri": chunks_uri,
                "languages": cast("list[JsonValue]", languages),
            },
        )
    else:
        event, payload = (
            BOOK_UPDATED,
            {
                "book_uri": book_uri,
                "chunks_uri": chunks_uri,
                "changed": cast("list[JsonValue]", changed),
            },
        )
    publisher.publish(
        Event(event=event, slug=slug, version=version, timestamp=clock.now(), payload=payload)
    )
