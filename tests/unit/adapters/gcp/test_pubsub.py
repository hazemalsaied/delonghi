"""`PubsubEventPublisher` (ARCH-28, EVT-01): `EventPublisher` port backed by Pub/Sub.

Isolated with a fake Pub/Sub publisher client (`tests/fakes/gcp.py`): no network call
(QA-06). Topic names are the Terraform topics of `infra/modules/pubsub/main.tf`
(dash-separated, e.g. `book-ingested`), while `Event.event` is dot-separated
(e.g. `book.ingested`, `delonghi.core.events`): the adapter must convert `.` to `-`.

Expected signature (not yet implemented):
    class PubsubEventPublisher:
        def __init__(self, client: pubsub_v1.PublisherClient, project_id: str) -> None: ...
        def publish(self, event: Event) -> None: ...
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from delonghi.core.ports import Event, EventPublisher
from tests.fakes.gcp import FakePubsubPublisherClient

PROJECT_ID = "delonghi-test-project"
NOW = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)


def _publisher(client: FakePubsubPublisherClient) -> object:
    from delonghi.adapters.gcp.pubsub import PubsubEventPublisher

    return PubsubEventPublisher(client, PROJECT_ID)


def _event(name: str) -> Event:
    return Event(event=name, slug="le-petit-prince-a71c0e94", version=1, timestamp=NOW, payload={})


def test_pubsub_event_publisher_implements_event_publisher_protocol() -> None:
    """Vérifie ARCH-28, ARCH-03 : `PubsubEventPublisher` est une implémentation du port `EventPublisher`."""
    assert isinstance(_publisher(FakePubsubPublisherClient()), EventPublisher)


def test_publish_converts_dot_separated_event_name_to_dash_separated_topic() -> None:
    """Vérifie EVT-01 : `book.ingested` est publié sur le topic Terraform `book-ingested`."""
    client = FakePubsubPublisherClient()
    publisher = _publisher(client)

    publisher.publish(_event("book.ingested"))

    assert len(client.published) == 1
    assert client.published[0].topic == f"projects/{PROJECT_ID}/topics/book-ingested"


def test_publish_sends_the_event_envelope_as_json_payload() -> None:
    """Vérifie EVT-01 : le message publié porte l'enveloppe d'événement complète en JSON."""
    client = FakePubsubPublisherClient()
    publisher = _publisher(client)
    event = _event("book.updated")

    publisher.publish(event)

    payload = json.loads(client.published[0].data.decode("utf-8"))
    assert payload["event"] == "book.updated"
    assert payload["slug"] == "le-petit-prince-a71c0e94"
    assert payload["version"] == 1


def test_publish_another_event_uses_its_own_topic() -> None:
    """Vérifie EVT-01 : chaque nom d'événement est converti vers son propre topic Terraform."""
    client = FakePubsubPublisherClient()
    publisher = _publisher(client)

    publisher.publish(_event("ingestion.requested"))
    publisher.publish(_event("step.completed"))

    topics = [message.topic for message in client.published]
    assert topics == [
        f"projects/{PROJECT_ID}/topics/ingestion-requested",
        f"projects/{PROJECT_ID}/topics/step-completed",
    ]
