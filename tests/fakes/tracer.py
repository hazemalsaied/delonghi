"""In-memory `Tracer` that records the session / trace / span / generation hierarchy."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager

from pydantic import JsonValue

from delonghi.core.ports import GenerationEnd, GenerationStart


class FakeGeneration:
    def __init__(self, tracer: FakeTracer, index: int) -> None:
        self._tracer = tracer
        self._index = index

    def end(self, end: GenerationEnd) -> None:
        start, _ = self._tracer.generations[self._index]
        self._tracer.generations[self._index] = (start, end)


class FakeTracer:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict[str, JsonValue]]] = []
        """`(kind, name, details)` in opening order; `kind` in session/trace/span/generation."""
        self.generations: list[tuple[GenerationStart, GenerationEnd | None]] = []
        self.path: list[str] = []
        """Names of the currently open scopes."""
        self.flush_count = 0

    @contextmanager
    def _scope(self, kind: str, name: str, details: dict[str, JsonValue]) -> Iterator[None]:
        self.events.append((kind, name, {"parent": "/".join(self.path), **details}))
        self.path.append(name)
        try:
            yield
        finally:
            self.path.pop()

    def session(
        self, session_id: str, *, user_id: str | None = None
    ) -> AbstractContextManager[None]:
        return self._scope("session", session_id, {"user_id": user_id})

    def trace(
        self,
        name: str,
        *,
        tags: Sequence[str] = (),
        metadata: Mapping[str, JsonValue] | None = None,
    ) -> AbstractContextManager[None]:
        return self._scope("trace", name, {"tags": list(tags), "metadata": dict(metadata or {})})

    def span(
        self, name: str, *, metadata: Mapping[str, JsonValue] | None = None
    ) -> AbstractContextManager[None]:
        return self._scope("span", name, {"metadata": dict(metadata or {})})

    @contextmanager
    def generation(self, start: GenerationStart) -> Iterator[FakeGeneration]:
        self.generations.append((start, None))
        with self._scope("generation", start.name, {}):
            yield FakeGeneration(self, len(self.generations) - 1)

    def flush(self) -> None:
        self.flush_count += 1
