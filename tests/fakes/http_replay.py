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
        if "text" in response:
            return httpx.Response(response["status"], text=response["text"])
        return httpx.Response(response["status"], json=response["body"])

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)


class CassetteRecorder(httpx.BaseTransport):
    """Wraps a real transport in `live` runs and records the responses into a cassette (QA-06)."""

    def __init__(self, inner: httpx.BaseTransport, path: Path, *, provider: str) -> None:
        self.inner = inner
        self.path = path
        self.provider = provider
        self.responses: list[dict[str, Any]] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        response = self.inner.handle_request(request)
        response.read()
        try:
            self.responses.append({"status": response.status_code, "body": response.json()})
        except ValueError:
            self.responses.append({"status": response.status_code, "text": response.text})
        return response

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"provider": self.provider, "responses": self.responses}
        self.path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
