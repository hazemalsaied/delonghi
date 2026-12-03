"""Local pipeline wiring shared by the CLI commands that run steps (`analyze`, `batch`,
`step`, `review`, `validate`, `toc --edit`, `run`)."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from delonghi.adapters.local.state_store import SqliteStateStore
from delonghi.adapters.local.storage import LocalStorage
from delonghi.adapters.local.usage_ledger import SqliteUsageLedger
from delonghi.adapters.registry import local_registry
from delonghi.cli.runtime import LocalContext, local_context
from delonghi.core.config import PipelineConfig, resolve_llm_schedule
from delonghi.core.container import AdapterRegistry, Ports, build_ports
from delonghi.core.models import IngestionJob, JobMode, JobStep, LlmSchedule, Sequence, StepStatus
from delonghi.core.orchestrator import Orchestrator
from delonghi.core.ports import Clock
from delonghi.core.pricing import load_pricing
from delonghi.core.sequences import SEQUENCE_A, SEQUENCE_B, SequenceRunner
from delonghi.core.steps import REGISTRY, Step
from delonghi.core.steps.registry import register_all

REPOSITORY_PRICING = Path(__file__).resolve().parents[3] / "config" / "pricing.yaml"

RegistryFactory = Callable[[LocalStorage, SqliteStateStore, SqliteUsageLedger], AdapterRegistry]


@dataclass
class PipelineContext:
    local: LocalContext
    ports: Ports
    orchestrator: Orchestrator
    runner: SequenceRunner


@contextmanager
def pipeline_context(
    runs_dir: Path,
    config_path: Path | None,
    *,
    registry_factory: RegistryFactory = local_registry,
    steps: Iterable[Step] | None = None,
    pricing_path: Path | None = REPOSITORY_PRICING,
) -> Iterator[PipelineContext]:
    """Full `Ports` and `SequenceRunner`.

    Unlike `local_context` (consultation only), this creates `runs_dir` if missing:
    a command that runs steps is allowed to start a fresh local state.

    `registry_factory`/`steps`/`pricing_path` default to the production local
    adapters, the real steps (`REGISTRY`, filled by `register_all`) and the
    repository's `config/pricing.yaml`; tests substitute fakes here instead of
    monkeypatching the module, to keep the seam explicit and typed.
    """
    runs_dir.mkdir(parents=True, exist_ok=True)
    with local_context(runs_dir, config_path) as local:
        registry = registry_factory(local.storage, local.store, local.ledger)
        pricing_grid = (
            load_pricing(pricing_path)
            if pricing_path is not None and pricing_path.is_file()
            else None
        )
        ports = build_ports(local.config, registry, pricing_grid=pricing_grid)
        if steps is None:
            register_all()
            steps = REGISTRY.values()
        orchestrator = Orchestrator(ports=ports, config=local.config, steps=steps)
        yield PipelineContext(
            local=local, ports=ports, orchestrator=orchestrator, runner=SequenceRunner(orchestrator)
        )


def new_job(
    clock: Clock,
    config: PipelineConfig,
    *,
    slug: str,
    version: int,
    user_id: str,
    mode: JobMode,
    batch_id: str | None = None,
    llm_schedule: LlmSchedule | None = None,
) -> IngestionJob:
    """A fresh sequence-A job, ready for `SequenceRunner.run_analysis` (SEQ-01).

    `llm_schedule` overrides SCH-07's config-resolved default (e.g. a CLI
    `--llm-schedule` flag); `None` keeps the default resolution.
    """
    return IngestionJob(
        id=str(uuid.uuid4()),
        slug=slug,
        version=version,
        user_id=user_id,
        mode=mode,
        batch_id=batch_id,
        config=config.model_dump(mode="json"),
        llm_schedule=llm_schedule or resolve_llm_schedule(config.scheduling.llm_schedule, mode),
        review_gate=config.review.review_gate,
        status=StepStatus.PENDING,
        sequence=Sequence.A,
        steps=[JobStep(step=s) for s in (*SEQUENCE_A, *SEQUENCE_B)],
        created_at=clock.now(),
    )
