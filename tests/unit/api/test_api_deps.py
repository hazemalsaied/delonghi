"""Vérifie ARCH-40, NFR-41 : `ApiDeps` expose les ports dont les routes de T-043
ont besoin, à savoir `EventPublisher` (publication de `ingestion.requested`,
`analysis.validated`, `generation.requested`) et `UsageLedger` (coûts agrégés du
tableau de bord)."""

from __future__ import annotations

from dataclasses import fields

from delonghi.core.ports import (
    Clock,
    EventPublisher,
    PdfReader,
    StateStore,
    Storage,
    UsageLedger,
)


def test_api_deps_declares_every_injected_port() -> None:
    """Vérifie ARCH-40, NFR-41 : `ApiDeps` déclare `event_publisher` et `usage_ledger` en plus des ports de T-042."""
    from delonghi.api.app import ApiDeps

    names = {f.name for f in fields(ApiDeps)}
    assert {
        "state_store",
        "storage",
        "clock",
        "verifier",
        "event_publisher",
        "usage_ledger",
        "pdf_reader",
    } <= names


def test_api_deps_accepts_the_in_memory_fakes(api_deps: object) -> None:
    """Vérifie ARCH-30 : `ApiDeps` se construit avec les faux en mémoire des ports (aucun adaptateur réel, QA-06)."""
    assert isinstance(api_deps.state_store, StateStore)  # type: ignore[attr-defined]
    assert isinstance(api_deps.storage, Storage)  # type: ignore[attr-defined]
    assert isinstance(api_deps.clock, Clock)  # type: ignore[attr-defined]
    assert isinstance(api_deps.event_publisher, EventPublisher)  # type: ignore[attr-defined]
    assert isinstance(api_deps.usage_ledger, UsageLedger)  # type: ignore[attr-defined]
    assert isinstance(api_deps.pdf_reader, PdfReader)  # type: ignore[attr-defined]
