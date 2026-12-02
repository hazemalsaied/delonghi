"""Tests de `publish_book_event` : enveloppe d'événement (EVT-01), `book.ingested` en
première version, `book.updated` ensuite avec `changed[]` (P13-08)."""

from __future__ import annotations

from datetime import UTC, datetime

from delonghi.core.events import publish_book_event
from tests.fakes import FakeClock, FakeEventPublisher

SLUG = "le-petit-prince-a71c0e94"


def test_publishes_book_ingested_on_first_version() -> None:
    """Vérifie P13-08 : à la version 1, l'événement publié est `book.ingested`, avec
    `book_uri`, `chunks_uri` et `languages` dans le payload."""
    publisher = FakeEventPublisher()
    clock = FakeClock()

    publish_book_event(
        publisher,
        clock,
        slug=SLUG,
        version=1,
        book_uri="runs/x/book.json",
        chunks_uri="runs/x/v1/13_export/chunks.jsonl",
        languages=["fra", "eng"],
        changed=["summaries"],
    )

    [event] = publisher.events
    assert event.event == "book.ingested"
    assert event.payload == {
        "book_uri": "runs/x/book.json",
        "chunks_uri": "runs/x/v1/13_export/chunks.jsonl",
        "languages": ["fra", "eng"],
    }
    assert "changed" not in event.payload


def test_publishes_book_updated_on_later_versions_with_changed_and_no_languages() -> None:
    """Vérifie P13-08 : à partir de la version 2, l'événement publié est
    `book.updated`, dont le payload porte `changed[]` et jamais `languages`."""
    publisher = FakeEventPublisher()
    clock = FakeClock()

    publish_book_event(
        publisher,
        clock,
        slug=SLUG,
        version=2,
        book_uri="runs/x/book.json",
        chunks_uri="runs/x/v2/13_export/chunks.jsonl",
        languages=["fra"],
        changed=["toc", "structure"],
    )

    [event] = publisher.events
    assert event.event == "book.updated"
    assert event.payload == {
        "book_uri": "runs/x/book.json",
        "chunks_uri": "runs/x/v2/13_export/chunks.jsonl",
        "changed": ["toc", "structure"],
    }
    assert "languages" not in event.payload


def test_book_updated_also_published_for_versions_beyond_two() -> None:
    """Vérifie P13-08 : `book.updated` (pas seulement `book.ingested`) est publié pour
    toute version strictement supérieure à 1, pas uniquement la version 2."""
    publisher = FakeEventPublisher()
    clock = FakeClock()

    publish_book_event(
        publisher,
        clock,
        slug=SLUG,
        version=5,
        book_uri="runs/x/book.json",
        chunks_uri=None,
        languages=[],
        changed=[],
    )

    [event] = publisher.events
    assert event.event == "book.updated"


def test_event_envelope_matches_evt01() -> None:
    """Vérifie EVT-01 : l'événement publié porte `event`, `schema_version`, `slug`,
    `version` et `timestamp` ; `timestamp` provient du `Clock` fourni, pas de l'heure
    système."""
    publisher = FakeEventPublisher()
    moment = datetime(2026, 3, 14, 9, 30, tzinfo=UTC)
    clock = FakeClock(start=moment)

    publish_book_event(
        publisher,
        clock,
        slug=SLUG,
        version=1,
        book_uri="runs/x/book.json",
        chunks_uri=None,
        languages=["fra"],
        changed=[],
    )

    [event] = publisher.events
    assert event.slug == SLUG
    assert event.version == 1
    assert event.timestamp == moment
    assert event.schema_version
