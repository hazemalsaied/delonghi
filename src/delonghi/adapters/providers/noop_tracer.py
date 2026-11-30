"""`NoopTracer`: used without Langfuse keys, with `tracer: noop`, and in tests (OBS-03)."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager, nullcontext

from pydantic import JsonValue

from delonghi.core.ports import GenerationEnd, GenerationStart


class NoopGeneration:
    def end(self, end: GenerationEnd) -> None:
        return None


class NoopTracer:
    def session(
        self, session_id: str, *, user_id: str | None = None
    ) -> AbstractContextManager[None]:
        return nullcontext()

    def trace(
        self,
        name: str,
        *,
        tags: Sequence[str] = (),
        metadata: Mapping[str, JsonValue] | None = None,
    ) -> AbstractContextManager[None]:
        return nullcontext()

    def span(
        self, name: str, *, metadata: Mapping[str, JsonValue] | None = None
    ) -> AbstractContextManager[None]:
        return nullcontext()

    @contextmanager
    def generation(self, start: GenerationStart) -> Iterator[NoopGeneration]:
        yield NoopGeneration()

    def flush(self) -> None:
        return None
