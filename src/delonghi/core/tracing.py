"""Tracer helpers for entry points (OBS-12)."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from delonghi.core.ports import Tracer


@contextmanager
def flushing(tracer: Tracer) -> Iterator[Tracer]:
    """Flush the tracer when the block ends, including on error (OBS-12). For CLI and worker."""
    try:
        yield tracer
    finally:
        tracer.flush()
