"""Structured JSON logs carrying the document, version, job and step (NFR-40).

One line of JSON per record, on stdout: that is what Cloud Logging ingests from a
Cloud Run container without an agent, and `severity`/`message` are the field names
it reads. A record emitted inside `log_context` also carries `slug`, `version`,
`job_id` and `step` — only those that are bound, since NFR-40 asks for them "when
applicable": a `"step": null` on a line emitted outside any step would claim a
step that does not exist and would make a query for a step's logs return lines
that belong to no step.

**Why the context is implicit.** Passing the four fields to every log call would
mean threading them through every function that might log, and they would be
forgotten exactly where they matter — in the error paths. They are bound once, in
`Orchestrator.run_step`, which is the only place where the four exist together;
everything the step calls inherits them, including the libraries it uses.

**No timestamp field.** The platform stamps the line on ingestion, and a timestamp
written here would have to come from the system clock, which the core does not read
(the `Clock` port exists for that, and a formatter has no ports). One truthful time
is better than two that disagree.

A `ContextVar` holds the bound fields, so concurrent requests in one process never
see each other's: it is bound per task, not per process. Threads started by hand
inherit the context of their creation, not of their creator's later calls — nothing
in the pipeline does that today.

The module is named `logging` inside `delonghi.core` and does not shadow the
standard library: imports are absolute, so `import logging` here is the stdlib.
"""

from __future__ import annotations

import json
import logging
import sys
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TextIO

__all__ = ["JsonFormatter", "configure_logging", "current_context", "log_context"]

_CONTEXT: ContextVar[Mapping[str, object] | None] = ContextVar("delonghi_log_context", default=None)
"""`None` rather than `{}`: a mutable default would be shared by every context."""


def current_context() -> Mapping[str, object]:
    """The fields bound by the enclosing `log_context` calls."""
    return _CONTEXT.get() or {}


@contextmanager
def log_context(**fields: object) -> Iterator[None]:
    """Bind fields onto every record emitted inside the block (NFR-40).

    Nesting adds: an inner `log_context(step=…)` keeps the enclosing `job_id`, and
    leaving it drops `step` alone. A `None` value binds nothing — "when applicable"
    again: an absent value is an absent key, not a null one.

    The restoration is in a `finally`, so a step that raises does not leak its own
    `step` onto the lines that report the failure further up.
    """
    bound = {key: value for key, value in fields.items() if value is not None}
    token = _CONTEXT.set({**current_context(), **bound})
    try:
        yield
    finally:
        _CONTEXT.reset(token)


class JsonFormatter(logging.Formatter):
    """One record, one line of JSON — exception trace included.

    The trace goes into `stack_trace` rather than being appended as extra lines:
    a multi-line log line is read as several broken records by every ingester,
    which is how a stack trace becomes unreadable at the moment it is needed.
    `stack_trace` is also the field Error Reporting looks at.
    """

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = dict(current_context())
        payload["severity"] = record.levelname
        payload["message"] = record.getMessage()
        payload["logger"] = record.name
        if record.exc_info is not None:
            payload["stack_trace"] = self.formatException(record.exc_info)
        if record.stack_info:
            payload["stack_info"] = self.formatStack(record.stack_info)
        # `default=str`: a log line is never worth an exception of its own, and
        # `json.dumps` raises on anything it does not know how to render.
        return json.dumps(payload, ensure_ascii=False, default=str)


class _JsonStdoutHandler(logging.StreamHandler):  # type: ignore[type-arg]
    """A marker class: `configure_logging` recognises its own handler by its type."""


def configure_logging(level: int = logging.INFO, stream: TextIO | None = None) -> None:
    """Install the JSON handler on the root logger, once (NFR-40).

    `stream` defaults to stdout, which is what a container's log agent reads. A CLI
    passes stderr instead: its own answer goes to stdout, and a log line mixed into it
    would corrupt output that something else pipes or parses. Cloud Logging reads both
    and takes the severity from the JSON, so neither choice loses a level.

    Idempotent: an entry point that is imported twice, or a worker that calls it
    before and after assembling its ports, must not double every line — duplicated
    logs are read as duplicated work.

    Handlers installed by something else (pytest's capture, uvicorn) are left
    alone: this adds a sink, it does not take the root logger over.

    A later call naming a **different** stream replaces its own handler rather than
    keeping the first: one process can run several entry points — a CLI inside a test
    session, a worker assembled after the API — and the first stream may be closed or
    captured elsewhere by then, which would send the lines nowhere.
    """
    root = logging.root
    root.setLevel(level)
    target = sys.stdout if stream is None else stream
    for handler in list(root.handlers):
        if isinstance(handler, _JsonStdoutHandler):
            if handler.stream is target:
                handler.setLevel(level)
                return
            root.removeHandler(handler)
    # The stream is resolved now, not at import: a host that replaces `sys.stdout` (a
    # test, a wrapper script) must see the lines it captures.
    handler = _JsonStdoutHandler(target)
    handler.setFormatter(JsonFormatter())
    handler.setLevel(level)
    root.addHandler(handler)
