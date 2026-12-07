"""Vérifie ARCH-40, ARCH-44, SCH-03, GEN-12 : la chaîne complète d'une demande de
traduction ad hoc, de `POST /books/{slug}/translations` jusqu'au worker.

L'API planifie la seule étape P11 d'un document déjà `completed` puis publie
`generation.requested` (T-043). Le worker ne doit alors **pas** relancer toute la
séquence B : `run_generation` la refuserait (SEQ-02 : un document `completed` n'est
ni `generation_scheduled` ni `failed` en B), et cela réexécuterait bien plus que ce
qui a été demandé. Il exécute donc uniquement les étapes laissées `scheduled`.

Sans ce comportement, une traduction demandée par l'API n'était jamais exécutée.
"""

from __future__ import annotations

from datetime import UTC, datetime

from delonghi.core.models import DocumentState, LlmSchedule, StepStatus
from delonghi.worker import resume
from delonghi.worker.generation import generate_or_defer, main
from tests.unit.worker.world import SLUG, make_job, make_world, pricing_grid

PEAK = datetime(2026, 1, 5, 2, 0, tzinfo=UTC)
"""Heure pleine pour DeepSeek : `config/pricing.yaml` déclare 01:00-04:00 et 06:00-10:00
UTC en semaine, et le 5 janvier 2026 est un lundi."""


def _world_with_scheduled_translation(*, llm_schedule: LlmSchedule = LlmSchedule.NOW, grid=None):
    """Un document terminé dont la seule étape P11 a été replanifiée par l'API."""
    world = make_world(
        jobs=[make_job(llm_schedule=llm_schedule)],
        book_state=DocumentState.COMPLETED,
        pricing_grid=grid,
    )
    job = world.job()
    steps = [
        entry.model_copy(
            update={"status": StepStatus.SCHEDULED, "scheduled_for": world.clock.now()}
        )
        if entry.step == "P11"
        else entry.model_copy(update={"status": StepStatus.DONE})
        for entry in job.steps
    ]
    world.store.save_job(job.model_copy(update={"steps": steps}))
    return world


def test_a_scheduled_translation_runs_only_that_step() -> None:
    """Vérifie GEN-12, ARCH-40 : seule l'étape P11 planifiée est exécutée, et le document terminé le reste."""
    world = _world_with_scheduled_translation()

    report = generate_or_defer(world.ctx, "job-1")

    assert world.log == ["P11"]
    assert report.state is DocumentState.COMPLETED
    assert world.book(SLUG).state is DocumentState.COMPLETED


def test_a_scheduled_translation_is_not_refused_as_an_unvalidated_generation() -> None:
    """Vérifie SEQ-02, ARCH-40 : la demande ne passe pas par `run_generation`, qui refuserait
    un document `completed` ; elle n'échoue donc pas."""
    world = _world_with_scheduled_translation()

    report = generate_or_defer(world.ctx, "job-1")

    assert report.outcomes != []
    assert all(outcome.status is StepStatus.DONE for outcome in report.outcomes)


def test_an_off_peak_translation_defers_only_its_own_step() -> None:
    """Vérifie SCH-03, SCH-04 : en heures pleines, seule l'étape demandée est reportée —
    pas toutes les étapes facturées de la séquence B."""
    world = _world_with_scheduled_translation(
        llm_schedule=LlmSchedule.OFF_PEAK, grid=pricing_grid()
    )
    world.clock.set(PEAK)

    generate_or_defer(world.ctx, "job-1")

    assert world.log == []
    scheduled = {e.step for e in world.job().steps if e.status is StepStatus.SCHEDULED}
    assert scheduled == {"P11"}


def test_resume_runs_a_due_translation_without_restarting_sequence_b(monkeypatch) -> None:
    """Vérifie SCH-05, ARCH-44 : la reprise Scheduler exécute l'étape due d'un document
    terminé, par le même aiguillage que le job de génération — et `resume.main` sort
    en 0, donc sans échec remonté à Cloud Run."""
    world = _world_with_scheduled_translation()
    assert resume.due_job_ids(world.ctx) == ["job-1"]
    monkeypatch.setattr("delonghi.worker.resume.worker_context", lambda: _as_context(world.ctx))

    assert resume.main() == 0

    assert world.log == ["P11"]
    assert world.book(SLUG).state is DocumentState.COMPLETED


def test_a_completed_document_without_any_scheduled_step_is_a_failure(monkeypatch, caplog) -> None:
    """Vérifie ARCH-40 : un job sans rien à générer est signalé, pas exécuté silencieusement."""
    world = make_world(book_state=DocumentState.COMPLETED)
    monkeypatch.setenv("DELONGHI_JOB_IDS", "job-1")
    monkeypatch.setattr("delonghi.worker.generation.worker_context", lambda: _as_context(world.ctx))

    assert main() == 1
    assert world.log == []


def _as_context(ctx):
    from contextlib import nullcontext

    return nullcontext(ctx)


def test_an_unbilled_targeted_step_runs_immediately_instead_of_being_deferred() -> None:
    """Vérifie SCH-04 : une étape ciblée qui n'est pas facturée par fenêtre ne doit
    jamais être reportée — SCH-04 l'interdit explicitement. Elle s'exécute donc tout
    de suite, même en heures pleines et même pour un job `off_peak`.

    P13 (export) n'appelle aucun modèle : il n'est pas dans `MODEL_STEPS`.
    """
    world = make_world(
        jobs=[make_job(llm_schedule=LlmSchedule.OFF_PEAK)],
        book_state=DocumentState.COMPLETED,
        pricing_grid=pricing_grid(),
    )
    job = world.job()
    steps = [
        entry.model_copy(
            update={"status": StepStatus.SCHEDULED, "scheduled_for": world.clock.now()}
        )
        if entry.step == "P13"
        else entry.model_copy(update={"status": StepStatus.DONE})
        for entry in job.steps
    ]
    world.store.save_job(job.model_copy(update={"steps": steps}))
    world.clock.set(PEAK)

    generate_or_defer(world.ctx, "job-1")

    assert world.log == ["P13"]
    assert all(e.status is not StepStatus.SCHEDULED for e in world.job().steps)
