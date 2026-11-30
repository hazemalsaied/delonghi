"""HTTP transport replaying a recorded cassette (QA-06: no network in tests)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx

CASSETTES = Path(__file__).resolve().parents[1] / "cassettes"


class Replay:
    """`httpx.MockTransport` handler: returns the cassette responses in order, keeps requests."""

    def __init__(self, cassette: str) -> None:
        data = json.loads((CASSETTES / cassette).read_text(encoding="utf-8"))
        self.responses: list[dict[str, Any]] = list(data["responses"])
        self.requests: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(
            {
                "url": str(request.url),
                "headers": dict(request.headers),
                "body": json.loads(request.content),
            }
        )
        response = self.responses.pop(0)
        return httpx.Response(response["status"], json=response["body"])

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)
