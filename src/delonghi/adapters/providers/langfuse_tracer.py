"""`LangfuseTracer`: the `Tracer` port on Langfuse Cloud (ADR-017, §17.2).

Hierarchy (OBS-04): session = document version, trace = step run, span = sub-operation,
generation = model call. The client is the official Python SDK, major version pinned
in `pyproject.toml` (OBS-02); tests pass a simulated client with the same methods.

- OBS-05: trace tags get `env:{environment}`; session and user come from `session()`.
- OBS-06/07: generations carry model, parameters, tokens and the ledger's cost.
- OBS-11: `capture_io: metadata_only` drops inputs and outputs; anything holding
  bytes (an image) is never sent.
- OBS-13: a Langfuse failure is logged as a warning and never fails the call.
- OBS-17: sampling is decided once per trace.
"""

from __future__ import annotations

import logging
import os
import random
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager
from contextvars import ContextVar
from types import TracebackType
from typing import Any, Literal

from pydantic import JsonValue

from delonghi.adapters.providers.noop_tracer import NoopGeneration, NoopTracer
from delonghi.core.config import resolve_environment
from delonghi.core.container import BuildContext
from delonghi.core.models import CallStatus
from delonghi.core.ports import GenerationEnd, GenerationStart, Tracer

logger = logging.getLogger(__name__)

CaptureIO = Literal["full", "metadata_only"]


class _LangfuseGeneration:
    def __init__(self, tracer: LangfuseTracer, observation: Any) -> None:
        self._tracer = tracer
        self._observation = observation

    def end(self, end: GenerationEnd) -> None:
        update: dict[str, Any] = {
            "usage_details": {
                "input": end.usage.input_tokens,
                "cached_input": end.usage.cached_input_tokens,
                "output": end.usage.output_tokens,
            },
            "cost_details": {"total": end.cost_usd},
            "metadata": {
                "pricing_window": end.pricing_window.value,
                "usage_record_id": end.usage_record_id,
                "latency_ms": end.latency_ms,
                "status": end.status.value,
            },
            "level": "ERROR" if end.status is CallStatus.ERROR else "DEFAULT",
        }
        if end.usage.pages is not None:
            update["usage_details"]["pages"] = end.usage.pages
        if end.error is not None:
            update["status_message"] = end.error
        if self._tracer.capture_io == "full":
            update["output"] = self._tracer._safe_io(end.output)
        self._tracer._guard(lambda: self._observation.update(**update))


class LangfuseTracer:
    def __init__(
        self,
        client: Any,
        *,
        capture_io: CaptureIO,
        sample_rate: float,
        environment: str,
        sampler: Callable[[], float] = random.random,
    ) -> None:
        self.client = client
        self.capture_io = capture_io
        self.sample_rate = sample_rate
        self.environment = environment
        self._sampler = sampler
        # Per-context state: concurrent map units (threads, asyncio) never mix traces.
        self._session: ContextVar[tuple[str | None, str | None]] = ContextVar(
            f"langfuse_session_{id(self)}", default=(None, None)
        )
        self._sampled: ContextVar[bool | None] = ContextVar(
            f"langfuse_sampled_{id(self)}", default=None
        )

    # --- port --------------------------------------------------------------------------------------

    @contextmanager
    def session(self, session_id: str, *, user_id: str | None = None) -> Iterator[None]:
        token = self._session.set((session_id, user_id))
        try:
            yield
        finally:
            self._session.reset(token)

    @contextmanager
    def trace(
        self,
        name: str,
        *,
        tags: Sequence[str] = (),
        metadata: Mapping[str, JsonValue] | None = None,
    ) -> Iterator[None]:
        sampled = self._draw()
        token = self._sampled.set(sampled)
        try:
            if not sampled:
                yield
                return
            meta = dict(metadata or {})
            with self._safe(lambda: self.client.start_as_current_span(name=name, metadata=meta)):
                session_id, user_id = self._session.get()
                self._guard(
                    lambda: self.client.update_current_trace(
                        name=name,
                        session_id=session_id,
                        user_id=user_id,
                        tags=[*tags, f"env:{self.environment}"],
                        metadata=meta,
                    )
                )
                yield
        finally:
            self._sampled.reset(token)

    @contextmanager
    def span(self, name: str, *, metadata: Mapping[str, JsonValue] | None = None) -> Iterator[None]:
        if not self._active():
            yield
            return
        meta = dict(metadata or {})
        with self._safe(lambda: self.client.start_as_current_span(name=name, metadata=meta)):
            yield

    @contextmanager
    def generation(self, start: GenerationStart) -> Iterator[Any]:
        if not self._active():
            yield NoopGeneration()
            return
        attributes: dict[str, Any] = {
            "model": start.model,
            "model_parameters": dict(start.parameters),
            "metadata": {"provider": start.provider, **start.metadata},
        }
        if self.capture_io == "full":
            attributes["input"] = self._safe_io(start.input)
        with self._safe(
            lambda: self.client.start_as_current_generation(name=start.name, **attributes)
        ) as observation:
            yield (
                NoopGeneration() if observation is None else _LangfuseGeneration(self, observation)
            )

    def flush(self) -> None:
        self._guard(self.client.flush)

    # --- internals ---------------------------------------------------------------------------------

    def _draw(self) -> bool:
        if self.sample_rate <= 0:
            return False
        return self.sample_rate >= 1 or self._sampler() < self.sample_rate

    def _active(self) -> bool:
        sampled = self._sampled.get()
        return self._draw() if sampled is None else sampled

    def _warn(self, exc: BaseException) -> None:
        logger.warning("Langfuse tracing failed, call continues: %s", exc)

    def _guard(self, action: Callable[[], object]) -> None:
        try:
            action()
        except Exception as exc:
            self._warn(exc)

    @contextmanager
    def _safe(self, factory: Callable[[], AbstractContextManager[Any]]) -> Iterator[Any]:
        """Enter a Langfuse context manager; its failures are logged, the body always runs."""
        try:
            manager = factory()
            observation = manager.__enter__()
        except Exception as exc:
            self._warn(exc)
            yield None
            return
        exc_info: tuple[type[BaseException] | None, BaseException | None, TracebackType | None] = (
            None,
            None,
            None,
        )
        try:
            yield observation
        except BaseException:
            exc_info = sys.exc_info()
            raise
        finally:
            try:
                manager.__exit__(*exc_info)
            except Exception as exc:
                self._warn(exc)

    def _safe_io(self, value: Any) -> Any:
        """The value, or `None` if it holds bytes (an image must never be sent, OBS-11)."""
        return None if _has_bytes(value) else value


def _has_bytes(value: Any) -> bool:
    if isinstance(value, bytes | bytearray | memoryview):
        return True
    if isinstance(value, Mapping):
        return any(_has_bytes(v) for v in value.values())
    if isinstance(value, list | tuple):
        return any(_has_bytes(v) for v in value)
    return False


def _langfuse_client(**kwargs: Any) -> Any:  # pragma: no cover - real SDK, live tests only
    from langfuse import Langfuse

    return Langfuse(**kwargs)


def noop_tracer_factory(ctx: BuildContext) -> Tracer:
    """Registry factory for `tracer: noop` (OBS-03)."""
    return NoopTracer()


def langfuse_tracer_factory(
    *,
    env: Mapping[str, str] | None = None,
    client_factory: Callable[..., Any] | None = None,
    allow_in_tests: bool = False,
) -> Callable[[BuildContext], Tracer]:
    """Registry factory for the `langfuse` tracer. Keys come from the environment only (CFG-06).

    Returns `NoopTracer` without both keys, and under pytest unless `allow_in_tests`
    (only the `live` test sets it), so that no test reaches the network (OBS-03, QA-06).
    Register `noop_tracer_factory` under the name `noop`.
    """

    def factory(ctx: BuildContext) -> Tracer:
        variables = os.environ if env is None else env
        public_key = variables.get("LANGFUSE_PUBLIC_KEY")
        secret_key = variables.get("LANGFUSE_SECRET_KEY")
        settings = ctx.config.observability
        under_tests = "PYTEST_CURRENT_TEST" in variables
        if not public_key or not secret_key or (under_tests and not allow_in_tests):
            return NoopTracer()
        environment = resolve_environment(
            settings.environment,
            running_tests=under_tests,
            in_cloud=bool(variables.get("K_SERVICE") or variables.get("CLOUD_RUN_JOB")),
        ).value
        client = (client_factory or _langfuse_client)(
            public_key=public_key,
            secret_key=secret_key,
            host=settings.langfuse_host,
            environment=environment,
        )
        return LangfuseTracer(
            client,
            capture_io=settings.capture_io,
            sample_rate=settings.sample_rate,
            environment=environment,
        )

    return factory
