"""Tests de `delonghi.worker.generation` : décision heures creuses du worker de
séquence B (SCH-03, SCH-04) et point d'entrée du Cloud Run Job (ARCH-41, ARCH-42).

Le monde de test reproduit l'état dans lequel l'API laisse le document avant de
publier `generation.requested` : document `generation_scheduled`, job de séquence B.
"""

from __future__ import annotations

import io
import json
import logging
from datetime import UTC, datetime

import pytest

from delonghi.core.logging import JsonFormatter
from delonghi.core.models import DocumentState, LlmSchedule, StepStatus
from delonghi.core.scheduling import resume_time, steps_to_defer
from delonghi.core.sequences import SEQUENCE_B
from delonghi.worker import generation as generation_module
from delonghi.worker.context import run_each
from delonghi.worker.generation import generate_or_defer
from tests.unit.worker.world import (
    SLUG,
    WorkerWorld,
    fixed_context,
    make_job,
    make_world,
    pricing_grid,
)

PEAK = datetime(2026, 1, 6, 2, 0, tzinfo=UTC)  # mardi 02:00 UTC, fenêtre pleine 01:00-04:00
OFF_PEAK = datetime(2026, 1, 6, 12, 0, tzinfo=UTC)  # mardi 12:00 UTC, heures creuses


def _world(
    *,
    llm_schedule: LlmSchedule = LlmSchedule.OFF_PEAK,
    with_grid: bool = True,
    now: datetime = PEAK,
) -> WorkerWorld:
    world = make_world(
        jobs=[make_job("job-1", llm_schedule=llm_schedule)],
        book_state=DocumentState.GENERATION_SCHEDULED,
        pricing_grid=pricing_grid() if with_grid else None,
    )
    world.clock.set(now)
    return world


# --- décision heures creuses (SCH-03) ----------------------------------------------------------


def test_generation_defers_an_off_peak_job_during_peak_hours() -> None:
    """Vérifie SCH-03 : un job `off_peak` reçu en heures pleines n'exécute pas la
    séquence B ; ses étapes facturées passent `scheduled` à l'heure de reprise."""
    world = _world()
    expected = resume_time(pricing_grid(), PEAK)
    assert expected is not None

    report = generate_or_defer(world.ctx, "job-1")

    assert world.log == []
    by_id = {step.step: step for step in world.job().steps}
    for step_id in steps_to_defer(SEQUENCE_B):
        assert by_id[step_id].status is StepStatus.SCHEDULED
        assert by_id[step_id].scheduled_for == expected
    assert report.state is DocumentState.GENERATION_SCHEDULED
    assert world.book().state is DocumentState.GENERATION_SCHEDULED


def test_generation_defers_only_the_billed_steps_of_sequence_b() -> None:
    """Vérifie SCH-03, SCH-04 : seules les étapes de B qui appellent un modèle facturé
    par fenêtre sont retardées ; les autres (P12, P13) restent `pending`."""
    world = _world()

    generate_or_defer(world.ctx, "job-1")

    by_id = {step.step: step for step in world.job().steps}
    billed = set(steps_to_defer(SEQUENCE_B))
    for step_id in SEQUENCE_B:
        if step_id in billed:
            assert by_id[step_id].status is StepStatus.SCHEDULED
        else:
            assert by_id[step_id].status is StepStatus.PENDING
            assert by_id[step_id].scheduled_for is None


def test_generation_runs_an_off_peak_job_outside_peak_hours() -> None:
    """Vérifie SCH-03 : un job `off_peak` reçu hors heures pleines s'exécute tout de
    suite, sans report (la séquence B complète le document)."""
    world = _world(now=OFF_PEAK)

    report = generate_or_defer(world.ctx, "job-1")

    assert world.log == list(SEQUENCE_B)
    assert report.state is DocumentState.COMPLETED
    assert world.book().state is DocumentState.COMPLETED


def test_generation_runs_a_now_job_even_during_peak_hours() -> None:
    """Vérifie SCH-03 : la décision ne s'applique qu'au mode `off_peak` ; un job `now`
    s'exécute immédiatement, même en heures pleines."""
    world = _world(llm_schedule=LlmSchedule.NOW, now=PEAK)

    report = generate_or_defer(world.ctx, "job-1")

    assert world.log == list(SEQUENCE_B)
    assert report.state is DocumentState.COMPLETED


def test_generation_runs_without_a_pricing_grid() -> None:
    """Vérifie SCH-03 : sans grille tarifaire (`ports.pricing_grid is None`), les heures
    pleines sont indéterminables : le worker exécute B plutôt que de reporter sans fin."""
    world = _world(with_grid=False, now=PEAK)

    report = generate_or_defer(world.ctx, "job-1")

    assert world.log == list(SEQUENCE_B)
    assert report.state is DocumentState.COMPLETED


@pytest.mark.parametrize(
    ("now", "deferred"),
    [
        (datetime(2026, 1, 6, 0, 59, tzinfo=UTC), False),  # juste avant la fenêtre pleine
        (datetime(2026, 1, 6, 1, 0, tzinfo=UTC), True),  # début de fenêtre, inclus
        (datetime(2026, 1, 6, 3, 59, tzinfo=UTC), True),  # dernière minute de la fenêtre
        (datetime(2026, 1, 6, 4, 0, tzinfo=UTC), False),  # fin de fenêtre, exclue
    ],
)
def test_generation_decision_at_the_peak_window_boundaries(now: datetime, deferred: bool) -> None:
    """Vérifie SCH-03 : bornes de la fenêtre d'heures pleines DeepSeek (début inclus,
    fin exclue) — le worker reporte strictement à l'intérieur de la fenêtre."""
    world = _world(now=now)

    generate_or_defer(world.ctx, "job-1")

    if deferred:
        assert world.log == []
    else:
        assert world.log == list(SEQUENCE_B)


# --- point d'entrée du Cloud Run Job (ARCH-41, ARCH-42) ----------------------------------------


def test_generation_main_runs_sequence_b_on_its_share(monkeypatch: pytest.MonkeyPatch) -> None:
    """Vérifie ARCH-41, ARCH-42 : `worker-generation` exécute la séquence B sur la part
    de la tâche (`DELONGHI_JOB_IDS` filtré par `CLOUD_RUN_TASK_INDEX`) et sort en 0."""
    world = _world(llm_schedule=LlmSchedule.NOW, now=OFF_PEAK)
    monkeypatch.setattr(generation_module, "worker_context", lambda: fixed_context(world))
    monkeypatch.setenv("DELONGHI_JOB_IDS", "job-1")

    assert generation_module.main() == 0
    assert world.log == list(SEQUENCE_B)
    assert world.book().state is DocumentState.COMPLETED


def test_generation_main_without_any_job_does_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Vérifie ARCH-42 : sans job dans sa part, la tâche sort en 0 sans rien exécuter."""
    world = _world()
    monkeypatch.setattr(generation_module, "worker_context", lambda: fixed_context(world))

    assert generation_module.main() == 0
    assert world.log == []


def test_generation_main_reports_a_failed_document_in_its_exit_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vérifie ARCH-41, ARCH-42 : un job dont la génération lève sort en 1, tandis que
    les autres jobs de la part sont tout de même traités."""
    world = _world(llm_schedule=LlmSchedule.NOW, now=OFF_PEAK)
    monkeypatch.setattr(generation_module, "worker_context", lambda: fixed_context(world))
    monkeypatch.setenv("DELONGHI_JOB_IDS", "job-absent,job-1")

    assert generation_module.main() == 1
    assert world.log == list(SEQUENCE_B)


def test_a_deferral_is_logged_with_the_document_it_postpones() -> None:
    """Vérifie NFR-40 : la ligne d'un report en heures creuses porte `slug` et `job_id` en
    champs JSON.

    Un report n'est pas une étape : il est journalisé hors de l'orchestrateur, qui est le
    seul endroit où le contexte était lié. Sans cela, « pourquoi ce document n'a-t-il rien
    produit cette nuit ? » ne se répond pas par une recherche sur son `slug`.
    """
    world = _world()
    sink = io.StringIO()
    handler = logging.StreamHandler(sink)
    handler.setFormatter(JsonFormatter())
    logging.root.addHandler(handler)
    previous = logging.root.level
    logging.root.setLevel(logging.DEBUG)
    try:
        run_each(["job-1"], "generation", lambda job_id: generate_or_defer(world.ctx, job_id))
    finally:
        logging.root.removeHandler(handler)
        logging.root.setLevel(previous)

    records = [json.loads(line) for line in sink.getvalue().splitlines() if line.strip()]
    deferred = [record for record in records if "deferred" in str(record.get("message", ""))]
    assert deferred, records
    assert deferred[0]["slug"] == SLUG
    assert deferred[0]["job_id"] == "job-1"
