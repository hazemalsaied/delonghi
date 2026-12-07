"""Tests de `delonghi.worker.resume`, cible de Cloud Scheduler (SCH-05, ARCH-44),
et de `delonghi.worker.analysis`, le job de séquence A (ARCH-41, ARCH-42)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from delonghi.core.models import DocumentState, LlmSchedule, StepStatus
from delonghi.core.scheduling import mark_scheduled, steps_to_defer
from delonghi.core.sequences import SEQUENCE_A, SEQUENCE_B
from delonghi.worker import analysis as analysis_module
from delonghi.worker import resume as resume_module
from delonghi.worker.resume import due_job_ids
from tests.unit.worker.world import WorkerWorld, fixed_context, make_job, make_world

RESUME_AT = datetime(2026, 1, 6, 4, 0, tzinfo=UTC)


def _scheduled_world(
    *, scheduled_for: datetime = RESUME_AT, now: datetime = RESUME_AT
) -> WorkerWorld:
    """Un document validé dont les étapes facturées de B ont été planifiées."""
    world = make_world(
        jobs=[make_job("job-1", llm_schedule=LlmSchedule.OFF_PEAK)],
        book_state=DocumentState.GENERATION_SCHEDULED,
    )
    mark_scheduled(world.store, world.job(), steps_to_defer(SEQUENCE_B), scheduled_for)
    world.clock.set(now)
    return world


# --- due_job_ids (SCH-05) -----------------------------------------------------------------------


def test_due_job_ids_lists_jobs_whose_scheduled_time_has_come() -> None:
    """Vérifie SCH-05 : la tâche Scheduler sélectionne les jobs qui ont au moins une
    étape `scheduled` dont l'heure est atteinte."""
    world = _scheduled_world()
    assert due_job_ids(world.ctx) == ["job-1"]


def test_due_job_ids_ignores_a_job_scheduled_later() -> None:
    """Vérifie SCH-05 : borne basse — une étape planifiée pour plus tard n'est pas due
    une seconde avant son heure, et son job n'est pas reprise."""
    world = _scheduled_world(now=RESUME_AT - timedelta(seconds=1))
    assert due_job_ids(world.ctx) == []


def test_due_job_ids_includes_a_job_overdue() -> None:
    """Vérifie SCH-05 : une étape dont l'heure est passée reste due (une fenêtre manquée
    n'abandonne pas le document)."""
    world = _scheduled_world(now=RESUME_AT + timedelta(hours=6))
    assert due_job_ids(world.ctx) == ["job-1"]


def test_due_job_ids_ignores_jobs_without_any_scheduled_step() -> None:
    """Vérifie SCH-05 : un job sans étape `scheduled` n'est jamais reprise par le
    Scheduler, même si son document attend encore."""
    world = make_world(jobs=[make_job("job-1")], book_state=DocumentState.GENERATION_SCHEDULED)
    world.clock.set(RESUME_AT)
    assert due_job_ids(world.ctx) == []


def test_due_job_ids_is_sorted_and_limited_to_due_jobs() -> None:
    """Vérifie SCH-05 : la liste est triée et ne contient que les jobs dus, les autres
    jobs du `StateStore` étant laissés de côté."""
    world = make_world(
        jobs=[
            make_job("job-b", slug="b-doc-00000002", llm_schedule=LlmSchedule.OFF_PEAK),
            make_job("job-a", slug="a-doc-00000001", llm_schedule=LlmSchedule.OFF_PEAK),
            make_job("job-later", slug="c-doc-00000003", llm_schedule=LlmSchedule.OFF_PEAK),
            make_job("job-plain", slug="d-doc-00000004"),
        ],
        book_state=DocumentState.GENERATION_SCHEDULED,
    )
    defer = steps_to_defer(SEQUENCE_B)
    for job_id in ("job-a", "job-b"):
        mark_scheduled(world.store, world.job(job_id), defer, RESUME_AT)
    mark_scheduled(world.store, world.job("job-later"), defer, RESUME_AT + timedelta(days=1))
    world.clock.set(RESUME_AT)

    assert due_job_ids(world.ctx) == ["job-a", "job-b"]


# --- main (ARCH-44, SCH-05) ---------------------------------------------------------------------


def test_resume_main_runs_the_due_steps_and_completes_the_document(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vérifie ARCH-44, SCH-05 : le job déclenché par Cloud Scheduler reprend les étapes
    planifiées via `SequenceRunner.run_generation`, ce qui fait aussi passer le document
    de `generation_scheduled` à `completed` (ce que `core.scheduling.resume_scheduled`
    ne fait pas)."""
    world = _scheduled_world()
    monkeypatch.setattr(resume_module, "worker_context", lambda: fixed_context(world))

    assert resume_module.main() == 0
    assert world.log == list(SEQUENCE_B)
    assert world.book().state is DocumentState.COMPLETED
    assert all(
        step.status is StepStatus.DONE for step in world.job().steps if step.step in SEQUENCE_B
    )


def test_resume_main_does_nothing_when_no_step_is_due(monkeypatch: pytest.MonkeyPatch) -> None:
    """Vérifie SCH-05 : déclenchée hors fenêtre utile, la tâche Scheduler ne reprend
    rien et sort en 0 (elle tourne à chaque fenêtre, même sans travail)."""
    world = _scheduled_world(now=RESUME_AT - timedelta(hours=1))
    monkeypatch.setattr(resume_module, "worker_context", lambda: fixed_context(world))

    assert resume_module.main() == 0
    assert world.log == []
    assert world.book().state is DocumentState.GENERATION_SCHEDULED


def test_resume_main_only_takes_its_own_share_of_the_due_jobs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vérifie ARCH-42, ARCH-44 : la reprise se partage entre les tâches Cloud Run comme
    le reste — la tâche 1 sur 2 ne reprend que le second job dû."""
    world = make_world(
        jobs=[
            make_job("job-a", slug="a-doc-00000001", llm_schedule=LlmSchedule.OFF_PEAK),
            make_job("job-b", slug="b-doc-00000002", llm_schedule=LlmSchedule.OFF_PEAK),
        ],
        book_state=DocumentState.GENERATION_SCHEDULED,
    )
    for job_id in ("job-a", "job-b"):
        mark_scheduled(world.store, world.job(job_id), steps_to_defer(SEQUENCE_B), RESUME_AT)
    world.clock.set(RESUME_AT)
    monkeypatch.setattr(resume_module, "worker_context", lambda: fixed_context(world))
    monkeypatch.setenv("CLOUD_RUN_TASK_COUNT", "2")
    monkeypatch.setenv("CLOUD_RUN_TASK_INDEX", "1")

    assert resume_module.main() == 0
    assert world.book("b-doc-00000002").state is DocumentState.COMPLETED
    assert world.book("a-doc-00000001").state is DocumentState.GENERATION_SCHEDULED


# --- worker-analysis (ARCH-41, ARCH-42) ---------------------------------------------------------


def test_analysis_main_runs_sequence_a_on_its_share(monkeypatch: pytest.MonkeyPatch) -> None:
    """Vérifie ARCH-41, ARCH-42 : `worker-analysis` exécute la séquence A sur sa part et
    laisse le document en attente de validation."""
    world = make_world(jobs=[make_job("job-1")])
    monkeypatch.setattr(analysis_module, "worker_context", lambda: fixed_context(world))
    monkeypatch.setenv("DELONGHI_JOB_IDS", "job-1")

    assert analysis_module.main() == 0
    assert world.log == list(SEQUENCE_A)
    assert world.book().state is DocumentState.AWAITING_VALIDATION


def test_analysis_main_expands_a_batch_and_takes_one_document_per_task(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vérifie ARCH-42 : un batch lance une tâche par document — la tâche 0 sur 2
    n'analyse que le premier document du batch, l'autre restant intouché."""
    world = make_world(
        jobs=[
            make_job("job-a", slug="a-doc-00000001", batch_id="batch-1"),
            make_job("job-b", slug="b-doc-00000002", batch_id="batch-1"),
        ]
    )
    monkeypatch.setattr(analysis_module, "worker_context", lambda: fixed_context(world))
    monkeypatch.setenv("DELONGHI_BATCH_ID", "batch-1")
    monkeypatch.setenv("CLOUD_RUN_TASK_COUNT", "2")
    monkeypatch.setenv("CLOUD_RUN_TASK_INDEX", "0")

    assert analysis_module.main() == 0
    assert world.book("a-doc-00000001").state is DocumentState.AWAITING_VALIDATION
    assert world.book("b-doc-00000002").state is DocumentState.ANALYSIS_PENDING


def test_analysis_main_without_any_job_does_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Vérifie ARCH-42 : sans `DELONGHI_JOB_IDS` ni `DELONGHI_BATCH_ID`, la tâche sort
    en 0 sans analyser quoi que ce soit."""
    world = make_world(jobs=[make_job("job-1")])
    monkeypatch.setattr(analysis_module, "worker_context", lambda: fixed_context(world))

    assert analysis_module.main() == 0
    assert world.log == []
