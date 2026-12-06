"""`EventPublisher` port backed by Pub/Sub (ARCH-03, ARCH-28, EVT-01, ADR-007).

Event names are dot-separated (`book.ingested`, `delonghi.core.events`); Terraform
topics are dash-separated (`book-ingested`, `infra/modules/pubsub/main.tf`).
"""

from __future__ import annotations

from typing import Any

from delonghi.core.ports import Event


class PubsubEventPublisher:
    """Publishes the event envelope as JSON to the Pub/Sub topic matching its name."""

    def __init__(self, client: Any, project_id: str) -> None:
        self._client = client
        self._project_id = project_id

    def publish(self, event: Event) -> None:
        topic = event.event.replace(".", "-")
        topic_path = self._client.topic_path(self._project_id, topic)
        future = self._client.publish(topic_path, event.model_dump_json().encode("utf-8"))
        future.result(timeout=10)
