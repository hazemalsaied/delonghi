"""Monde de test partagé par les tests des points d'entrée Cloud Run Jobs (ARCH-07, ARCH-41).

Les trois points d'entrée (`analysis`, `generation`, `resume`) ne sont testés qu'avec
les faux de `tests/fakes/` : aucun appel GCP, aucun réseau (QA-06). `worker_context()`
n'est jamais exécuté « pour de vrai » : les tests construisent eux-mêmes un
`WorkerContext`, exactement comme `tests/unit/test_sequences.py` construit son
`SequenceRunner`.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from delonghi.core.config import load_config
from delonghi.core.container import build_ports
from delonghi.core.models import (
    Book,
    DocumentState,
    IngestionJob,
    JobMode,
    JobStep,
    LlmSchedule,
    ReviewGate,
    StepStatus,
)
from delonghi.core.models import (
    Sequence as SequenceName,
)
from delonghi.core.orchestrator import Orchestrator
from delonghi.core.pricing import PricingGrid, load_pricing
from delonghi.core.sequences import SEQUENCE_A, SEQUENCE_B, SequenceRunner
from delonghi.core.steps import StepContext, StepResult
from delonghi.worker.context import WorkerContext
from tests.fakes import DEFAULT_NOW, FakeClock, fake_registry

REPOSITORY_PRICING = Path(__file__).resolve().parents[3] / "config" / "pricing.yaml"
ALL_STEPS = SEQUENCE_A + SEQUENCE_B
SLUG = "le-petit-prince-a71c0e94"


@dataclass
class Recorder:
    """Étape factice qui note ses exécutions dans une liste partagée."""

    id: str
    name: str
    depends_on: tuple[str, ...]
    log: list[str]
    fail: bool = False

    def run(self, ctx: StepContext) -> StepResult:
        self.log.append(self.id)
        if self.fail:
            raise RuntimeError(f"{self.id} failed")
        return StepResult()


@dataclass
class WorkerWorld:
    """Un `WorkerContext` complet, câblé sur des faux, plus le journal des étapes."""

    ctx: WorkerContext
    log: list[str]
    clock: FakeClock

    @property
    def store(self):
        return self.ctx.ports.state_store

    def book(self, slug: str = SLUG) -> Book:
        book = self.store.get_book(slug)
        assert book is not None
        return book

    def job(self, job_id: str = "job-1") -> IngestionJob:
        job = self.store.get_job(job_id)
        assert job is not None
        return job


def make_job(
    job_id: str = "job-1",
    *,
    slug: str = SLUG,
    llm_schedule: LlmSchedule = LlmSchedule.NOW,
    batch_id: str | None = None,
    steps: Sequence[str] = ALL_STEPS,
    created_at: datetime = DEFAULT_NOW,
) -> IngestionJob:
    return IngestionJob(
        id=job_id,
        slug=slug,
        version=1,
        user_id="u1",
        mode=JobMode.BATCH,
        llm_schedule=llm_schedule,
        review_gate=ReviewGate.REQUIRED,
        status=StepStatus.PENDING,
        sequence=SequenceName.A,
        batch_id=batch_id,
        steps=[JobStep(step=s) for s in steps],
        created_at=created_at,
    )


def make_world(
    *,
    jobs: Sequence[IngestionJob] | None = None,
    book_state: DocumentState = DocumentState.ANALYSIS_PENDING,
    pricing_grid: PricingGrid | None = None,
    failing: str | None = None,
    depends: Mapping[str, Sequence[str]] | None = None,
) -> WorkerWorld:
    """Un `WorkerContext` équivalent à celui de `worker_context()`, mais sur les faux.

    `depends` donne leurs dépendances aux étapes factices (vide par défaut) : sans
    elles, `run_step` n'invalide rien et STEP-09 n'est pas observable.
    """
    config = load_config()
    ports = build_ports(config, fake_registry(), pricing_grid=pricing_grid)
    clock = ports.clock
    assert isinstance(clock, FakeClock)
    log: list[str] = []
    graph = depends or {}
    steps = [
        Recorder(s, s.lower(), tuple(graph.get(s, ())), log, fail=(s == failing)) for s in ALL_STEPS
    ]

    job_list = list(jobs) if jobs is not None else [make_job()]
    for slug in sorted({job.slug for job in job_list}):
        ports.state_store.save_book(
            Book(
                slug=slug,
                sha256="a" * 64,
                original_filename="x.pdf",
                owner_id="u1",
                state=book_state,
            )
        )
    for job in job_list:
        ports.state_store.save_job(job)

    orchestrator = Orchestrator(ports=ports, config=config, steps=steps)
    ctx = WorkerContext(
        config=config,
        ports=ports,
        runner=SequenceRunner(orchestrator),
        project_id="delonghi-test",
    )
    return WorkerWorld(ctx=ctx, log=log, clock=clock)


def pricing_grid() -> PricingGrid:
    return load_pricing(REPOSITORY_PRICING)


@contextmanager
def fixed_context(world: WorkerWorld) -> Iterator[WorkerContext]:
    """Remplaçant de `worker_context()` : rend le contexte déjà construit."""
    yield world.ctx
