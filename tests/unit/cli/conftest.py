"""Fixtures partagées par les tests CLI de la séquence B (`generate`, `translate`,
`export`) : contrairement à `test_pipeline_commands.py` (séquence A, P0 à P8
factices), ces commandes ont besoin d'étapes factices couvrant aussi P9 à P13,
et d'un document déjà validé, construit directement dans le `StateStore`
plutôt qu'en remontant tout `analyze`/`batch`/`validate` (hors périmètre de ces
tests : seul le branchement CLI de `generate`/`translate`/`export` nous intéresse)."""

from __future__ import annotations

import functools
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pytest

from delonghi.cli.pipeline import PipelineContext, pipeline_context
from delonghi.core.container import AdapterRegistry
from delonghi.core.models import (
    Book,
    DocumentState,
    IngestionJob,
    JobMode,
    JobStep,
    LlmSchedule,
    ReviewGate,
    Sequence,
    StepStatus,
)
from delonghi.core.steps import SEQUENCE_A, SEQUENCE_B
from delonghi.core.steps.base import StepContext, StepResult
from tests.fakes import (
    FakeClock,
    FakeEventPublisher,
    FakeExtractor,
    FakeImageProcessor,
    FakeLLMProvider,
    FakeMetadataSource,
    FakeOcrEngine,
    FakePdfReader,
    FakeTracer,
    FakeVisionProvider,
)

PDF_BYTES = b"%PDF-1.7 fake content for the CLI tests"

FULL_DEPENDS_ON: dict[str, tuple[str, ...]] = {
    "P0": (),
    "P1": ("P0",),
    "P2": ("P1",),
    "P3": ("P1",),
    "P4": ("P1", "P3"),
    "P5": ("P0",),
    "P6": ("P4", "P5"),
    "P7": ("P5", "P6"),
    "P8": ("P5", "P7"),
    "P9": ("P8",),
    "P10": ("P6", "P9"),
    "P11": ("P6", "P9", "P10"),
    "P12": ("P7", "P8"),
    "P13": ("P2", "P3", "P7", "P9", "P10", "P11", "P12"),
}


@dataclass
class FullFakeStep:
    """Étape factice couvrant P0 à P13 ; P13 note en plus les formats d'export reçus
    (`ctx.config.steps.export.formats`), pour vérifier qu'un `--format` de la CLI ne
    s'applique qu'à l'appel courant."""

    id: str
    name: str
    depends_on: tuple[str, ...]
    log: list[str]
    formats_log: list[list[str]] | None = None
    fail: bool = False

    def run(self, ctx: StepContext) -> StepResult:
        self.log.append(self.id)
        if self.id == "P13" and self.formats_log is not None:
            self.formats_log.append(list(ctx.config.steps.export.formats))
        if self.fail:
            raise RuntimeError(f"{self.id} failed")
        return StepResult()


def full_fake_steps(
    log: list[str],
    *,
    formats_log: list[list[str]] | None = None,
    failing: str | None = None,
) -> list[FullFakeStep]:
    return [
        FullFakeStep(sid, sid.lower(), deps, log, formats_log=formats_log, fail=(sid == failing))
        for sid, deps in FULL_DEPENDS_ON.items()
    ]


def _recorder(ctx):  # type: ignore[no-untyped-def]
    assert ctx.recorder is not None
    return ctx.recorder


def _model(ctx):  # type: ignore[no-untyped-def]
    assert ctx.model is not None
    return ctx.model.model


def full_fake_registry_factory(storage, store, ledger) -> AdapterRegistry:  # type: ignore[no-untyped-def]
    registry = AdapterRegistry()
    registry.register("storage", "local", lambda ctx: storage)
    registry.register("state_store", "sqlite", lambda ctx: store)
    registry.register("usage_ledger", "sqlite", lambda ctx: ledger)
    registry.register("clock", "system", lambda ctx: FakeClock())
    registry.register("event_publisher", "log", lambda ctx: FakeEventPublisher())
    registry.register("ocr_engine", "tesseract", lambda ctx: FakeOcrEngine())
    registry.register("tracer", "noop", lambda ctx: FakeTracer())
    registry.register("tracer", "langfuse", lambda ctx: FakeTracer())
    registry.register(
        "metadata_source", "openlibrary", lambda ctx: FakeMetadataSource(name="openlibrary")
    )
    registry.register(
        "llm",
        "deepseek",
        lambda ctx: FakeLLMProvider(_recorder(ctx), provider="deepseek", model=_model(ctx)),
    )
    registry.register(
        "vision",
        "vertex",
        lambda ctx: FakeVisionProvider(_recorder(ctx), provider="vertex", model=_model(ctx)),
    )
    registry.register("pdf_reader", "pypdfium2", lambda ctx: FakePdfReader())
    registry.register("image_processor", "pillow", lambda ctx: FakeImageProcessor())
    registry.register("extractor", "docling", lambda ctx: FakeExtractor())
    return registry


_PATCHED_MODULES = ("analyze", "batch", "validate", "generate", "translate", "export")


@dataclass
class FullEnv:
    runs_dir: Path
    log: list[str] = field(default_factory=list)
    formats_log: list[list[str]] = field(default_factory=list)


def patch_full_pipeline(
    monkeypatch: pytest.MonkeyPatch,
    env: FullEnv,
    *,
    failing: str | None = None,
    pricing_path: Path | None = None,
    steps: Iterable[FullFakeStep] | None = None,
) -> None:
    patched = functools.partial(
        pipeline_context,
        registry_factory=full_fake_registry_factory,
        steps=steps
        if steps is not None
        else full_fake_steps(env.log, formats_log=env.formats_log, failing=failing),
        **({} if pricing_path is None else {"pricing_path": pricing_path}),
    )
    for module in _PATCHED_MODULES:
        monkeypatch.setattr(f"delonghi.cli.commands.{module}.pipeline_context", patched)


@pytest.fixture
def full_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FullEnv:
    e = FullEnv(runs_dir=tmp_path / "runs")
    patch_full_pipeline(monkeypatch, e)
    return e


def write_pdf(tmp_path: Path, name: str = "book.pdf") -> Path:
    path = tmp_path / name
    path.write_bytes(PDF_BYTES + name.encode())
    return path


def seed_document(
    pc: PipelineContext,
    slug: str,
    *,
    state: DocumentState,
    llm_schedule: LlmSchedule = LlmSchedule.NOW,
    owner_id: str = "local",
    step_overrides: dict[str, StepStatus] | None = None,
    scheduled_for: dict[str, datetime] | None = None,
) -> IngestionJob:
    """Construit directement un `Book` et son `IngestionJob` déjà avancés jusqu'à
    `state`, avec une entrée `JobStep` pour les 14 étapes (P0 à P13) : les commandes
    `generate`/`translate`/`export` ne passent pas par `analyze`/`batch`/`validate`
    dans ces tests (hors périmètre), seule leur propre logique CLI est exercée."""
    now = pc.ports.clock.now()
    book = Book(
        slug=slug,
        sha256="b" * 64,
        original_filename=f"{slug}.pdf",
        owner_id=owner_id,
        state=state,
    )
    pc.ports.state_store.save_book(book)

    statuses = {s: StepStatus.DONE for s in SEQUENCE_A}
    statuses.update({s: StepStatus.PENDING for s in SEQUENCE_B})
    if step_overrides:
        statuses.update(step_overrides)

    steps: list[JobStep] = []
    for step_id in (*SEQUENCE_A, *SEQUENCE_B):
        kwargs: dict[str, object] = {"step": step_id, "status": statuses[step_id]}
        if scheduled_for and step_id in scheduled_for:
            kwargs["scheduled_for"] = scheduled_for[step_id]
        steps.append(JobStep(**kwargs))  # type: ignore[arg-type]

    job = IngestionJob(
        id=str(uuid.uuid4()),
        slug=slug,
        version=1,
        user_id=owner_id,
        mode=JobMode.ONESHOT,
        llm_schedule=llm_schedule,
        review_gate=ReviewGate.REQUIRED,
        status=StepStatus.PENDING,
        sequence=Sequence.B,
        steps=steps,
        created_at=now,
    )
    pc.ports.state_store.save_job(job)
    return job
