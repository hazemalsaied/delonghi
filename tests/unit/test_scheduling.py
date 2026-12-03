"""Tests de `delonghi.core.scheduling` (SCH-03 à SCH-06, planification aux heures
creuses). Module pur, sans port : testé directement, sans `Ports`/`build_ports`,
sauf pour `resume_scheduled` qui a besoin d'un `Orchestrator` réel."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from delonghi.core.config import load_config
from delonghi.core.container import build_ports
from delonghi.core.models import IngestionJob, JobMode, JobStep, LlmSchedule, Sequence, StepStatus
from delonghi.core.orchestrator import Orchestrator
from delonghi.core.pricing import load_pricing
from delonghi.core.scheduling import (
    due_scheduled_steps,
    mark_scheduled,
    resume_scheduled,
    resume_time,
    steps_to_defer,
)
from delonghi.core.steps import MODEL_STEPS, SEQUENCE_A, SEQUENCE_B, StepContext, StepResult
from tests.fakes import FakeStateStore, fake_registry

PRICING_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "pricing_test.yaml"
SLUG = "scheduling-test-deadbeef"


def _utc(*args: int) -> datetime:
    return datetime(*args, tzinfo=UTC)


# --- steps_to_defer (SCH-04) ------------------------------------------------------------------


def test_steps_to_defer_is_exactly_model_steps() -> None:
    """Vérifie SCH-04 : seules les étapes qui appellent un modèle facturé (`MODEL_STEPS`,
    pas une énumération littérale séparée) sont susceptibles d'être retardées."""
    assert set(steps_to_defer(SEQUENCE_A + SEQUENCE_B)) == set(MODEL_STEPS)


def test_steps_to_defer_keeps_only_requested_ids() -> None:
    """Vérifie SCH-04 : `steps_to_defer` filtre la liste donnée, sans en ajouter."""
    assert steps_to_defer(["P0", "P1", "P2", "P9"]) == ["P1", "P9"]
    assert steps_to_defer(["P0", "P2", "P7", "P12", "P13"]) == []


def test_steps_to_defer_preserves_order() -> None:
    """Vérifie SCH-04 : l'ordre des identifiants donnés est préservé."""
    assert steps_to_defer(["P11", "P1", "P3"]) == ["P11", "P1", "P3"]


# --- resume_time (SCH-03) ---------------------------------------------------------------------


def test_resume_time_is_none_off_peak() -> None:
    """Vérifie SCH-03 : hors heures pleines, il n'y a rien à reporter (`None`)."""
    grid = load_pricing(PRICING_PATH)
    # Monday 12:00 UTC is outside both DeepSeek peak windows (01-04, 06-10).
    assert resume_time(grid, _utc(2026, 1, 5, 12, 0)) is None


def test_resume_time_during_peak_is_the_next_off_peak_start() -> None:
    """Vérifie SCH-03 : en heures pleines, l'heure de reprise est le début de la
    prochaine fenêtre creuse (`next_off_peak_start`)."""
    grid = load_pricing(PRICING_PATH)
    moment = _utc(2026, 1, 6, 2, 0)  # Tuesday 02:00 UTC: inside the 01:00-04:00 peak window.
    assert resume_time(grid, moment) == _utc(2026, 1, 6, 4, 0)


def test_resume_time_uses_the_given_provider() -> None:
    """Vérifie SCH-03 : le fournisseur par défaut est `deepseek`, mais un autre
    fournisseur (ses propres fenêtres) peut être demandé."""
    grid = load_pricing(PRICING_PATH)
    moment = _utc(2026, 1, 9, 23, 0)  # Friday 23:00 UTC: inside the `night` peak window.
    assert resume_time(grid, moment, provider="deepseek") is None
    # `night`'s Friday 22:00-02:00 window chains into Saturday's 02:00-03:00 one.
    assert resume_time(grid, moment, provider="night") == _utc(2026, 1, 10, 3, 0)


def test_resume_time_boundary_at_peak_window_edges() -> None:
    """Vérifie SCH-03 : bornes de la fenêtre pleine (début inclus, fin exclue)."""
    grid = load_pricing(PRICING_PATH)
    assert resume_time(grid, _utc(2026, 1, 5, 1, 0)) == _utc(2026, 1, 5, 4, 0)  # start, included
    assert resume_time(grid, _utc(2026, 1, 5, 0, 59)) is None  # just before, off-peak
    assert resume_time(grid, _utc(2026, 1, 5, 4, 0)) is None  # end, excluded (already off-peak)


# --- mark_scheduled (SCH-03) -------------------------------------------------------------------


def _job(
    step_ids: tuple[str, ...], *, llm_schedule: LlmSchedule = LlmSchedule.OFF_PEAK
) -> IngestionJob:
    return IngestionJob(
        id="job-1",
        slug=SLUG,
        version=1,
        user_id="u1",
        mode=JobMode.BATCH,
        llm_schedule=llm_schedule,
        review_gate="required",  # type: ignore[arg-type]
        status=StepStatus.PENDING,
        sequence=Sequence.B,
        steps=[JobStep(step=s) for s in step_ids],
        created_at=_utc(2026, 1, 5, 12, 0),
    )


def test_mark_scheduled_sets_status_and_scheduled_for_on_listed_steps() -> None:
    """Vérifie SCH-03 : les étapes données passent à `scheduled` avec `scheduled_for`."""
    store = FakeStateStore()
    job = _job(SEQUENCE_B)
    resume_at = _utc(2026, 1, 6, 4, 0)

    updated = mark_scheduled(store, job, steps_to_defer(SEQUENCE_B), resume_at)

    by_id = {s.step: s for s in updated.steps}
    for step_id in steps_to_defer(SEQUENCE_B):
        assert by_id[step_id].status is StepStatus.SCHEDULED
        assert by_id[step_id].scheduled_for == resume_at


def test_mark_scheduled_leaves_other_steps_untouched() -> None:
    """Vérifie SCH-04 : les entrées non listées (ex. P12, P13, pas de modèle facturé
    par fenêtre) restent inchangées."""
    store = FakeStateStore()
    job = _job(SEQUENCE_B)
    resume_at = _utc(2026, 1, 6, 4, 0)

    updated = mark_scheduled(store, job, steps_to_defer(SEQUENCE_B), resume_at)

    by_id = {s.step: s for s in updated.steps}
    for step_id in set(SEQUENCE_B) - set(steps_to_defer(SEQUENCE_B)):
        assert by_id[step_id].status is StepStatus.PENDING
        assert by_id[step_id].scheduled_for is None


def test_mark_scheduled_persists_the_job() -> None:
    """Vérifie SCH-03 : le job mis à jour est persisté dans le `StateStore`."""
    store = FakeStateStore()
    job = _job(SEQUENCE_B)
    resume_at = _utc(2026, 1, 6, 4, 0)

    mark_scheduled(store, job, steps_to_defer(SEQUENCE_B), resume_at)

    stored = store.get_job("job-1")
    assert stored is not None
    by_id = {s.step: s for s in stored.steps}
    assert by_id["P9"].status is StepStatus.SCHEDULED


def test_mark_scheduled_ignores_ids_absent_from_job_steps() -> None:
    """Vérifie SCH-03 : un id de `step_ids` absent de `job.steps` est ignoré sans erreur."""
    store = FakeStateStore()
    job = _job(("P0", "P2"))  # a job tracking only steps without a billed model.
    resume_at = _utc(2026, 1, 6, 4, 0)

    updated = mark_scheduled(store, job, steps_to_defer(SEQUENCE_B), resume_at)

    assert [s.step for s in updated.steps] == ["P0", "P2"]
    assert all(s.status is StepStatus.PENDING for s in updated.steps)


# --- due_scheduled_steps (SCH-05) ---------------------------------------------------------------


def test_due_scheduled_steps_selects_scheduled_and_reached() -> None:
    """Vérifie SCH-05 : les étapes `scheduled` dont `scheduled_for` est atteint sont dues."""
    job = _job(SEQUENCE_B)
    resume_at = _utc(2026, 1, 6, 4, 0)
    job = mark_scheduled(FakeStateStore(), job, steps_to_defer(SEQUENCE_B), resume_at)

    before = due_scheduled_steps(job, resume_at - timedelta(seconds=1))
    at = due_scheduled_steps(job, resume_at)
    after = due_scheduled_steps(job, resume_at + timedelta(hours=1))

    assert before == []
    assert set(at) == set(steps_to_defer(SEQUENCE_B))
    assert set(after) == set(steps_to_defer(SEQUENCE_B))


def test_due_scheduled_steps_ignores_non_scheduled_steps() -> None:
    """Vérifie SCH-05 : une étape sans `scheduled_for`, ou pas au statut `scheduled`,
    n'est jamais due."""
    job = _job(SEQUENCE_B)  # every step is `pending`, none `scheduled`.
    assert due_scheduled_steps(job, _utc(2026, 1, 20, 0, 0)) == []


# --- resume_scheduled (SCH-05, ticket T-038's `resume_scheduled(now)`) -------------------------


@dataclass
class _Recorder:
    id: str
    name: str
    depends_on: tuple[str, ...]
    log: list[str]

    def run(self, ctx: StepContext) -> StepResult:
        self.log.append(self.id)
        return StepResult()


def _orchestrator_world(step_ids: tuple[str, ...]) -> tuple[Orchestrator, list[str]]:
    config = load_config()
    ports = build_ports(config, fake_registry())
    log: list[str] = []
    steps = [_Recorder(s, s.lower(), (), log) for s in step_ids]
    return Orchestrator(ports=ports, config=config, steps=steps), log


def test_resume_scheduled_runs_due_steps_of_every_job() -> None:
    """Vérifie SCH-05 : `resume_scheduled(now)` reprend, pour chaque job du
    `StateStore`, les étapes `scheduled` dont l'heure est atteinte."""
    orchestrator, log = _orchestrator_world(("P9", "P10"))
    store = orchestrator.ports.state_store
    resume_at = _utc(2026, 1, 6, 4, 0)
    job = mark_scheduled(store, _job(("P9", "P10")), ["P9", "P10"], resume_at)
    store.save_job(job)

    results = resume_scheduled(resume_at, store, orchestrator)

    assert set(log) == {"P9", "P10"}
    assert set(results["job-1"][i].step for i in range(len(results["job-1"]))) == {"P9", "P10"}


def test_resume_scheduled_skips_jobs_with_nothing_due() -> None:
    """Vérifie SCH-05 : un job sans étape due n'apparaît pas dans le résultat."""
    orchestrator, log = _orchestrator_world(("P9",))
    store = orchestrator.ports.state_store
    future = _utc(2026, 1, 6, 4, 0)
    job = mark_scheduled(store, _job(("P9",)), ["P9"], future)
    store.save_job(job)

    results = resume_scheduled(future - timedelta(hours=1), store, orchestrator)

    assert results == {}
    assert log == []


def test_resume_scheduled_returns_nothing_without_any_job() -> None:
    """Vérifie SCH-05 : sans job planifié, `resume_scheduled` renvoie un dict vide."""
    orchestrator, _ = _orchestrator_world(())
    results = resume_scheduled(_utc(2026, 1, 6, 4, 0), orchestrator.ports.state_store, orchestrator)
    assert results == {}


# --- OPEN-05 / SCH-06 (configuration, pas de comportement différencié implémenté) --------------


def test_on_window_end_accepts_both_configured_values() -> None:
    """Vérifie SCH-06 : `finish_step` (défaut) et `suspend` sont tous deux des valeurs
    acceptées par `scheduling.on_window_end` ; la spec ne câble pas de point de reprise
    intra-étape distinct dans ce projet (aucune étape n'en expose), donc seule
    l'acceptation de la configuration est testée ici, pas un comportement différencié."""
    assert (
        load_config({"scheduling": {"on_window_end": "finish_step"}}).scheduling.on_window_end
        == "finish_step"
    )
    assert (
        load_config({"scheduling": {"on_window_end": "suspend"}}).scheduling.on_window_end
        == "suspend"
    )
    with pytest.raises(ValidationError):
        load_config({"scheduling": {"on_window_end": "something_else"}})


# --- STEP-01 : registre des 14 étapes -----------------------------------------------------------


def test_model_steps_is_exactly_the_billed_steps() -> None:
    """Vérifie SCH-04 : `MODEL_STEPS` liste exactement les étapes qui appellent un
    modèle facturé (P1, P3, P4, P5, P8, P9, P10, P11) — P6 n'en fait pas partie,
    malgré une ambiguïté de rédaction de SCH-04 dans `SPEC.md` à ce sujet."""
    assert frozenset({"P1", "P3", "P4", "P5", "P8", "P9", "P10", "P11"}) == MODEL_STEPS
    assert "P6" not in MODEL_STEPS


def test_register_all_fills_the_registry_with_the_fourteen_steps() -> None:
    """Vérifie STEP-01 : `register_all()` enregistre les 14 étapes P0 à P13 dans
    `REGISTRY`, chacune conforme au protocole `Step` (id, name, depends_on, run)."""
    from delonghi.core.steps import REGISTRY
    from delonghi.core.steps.registry import register_all

    register_all()

    assert set(REGISTRY) == {f"P{i}" for i in range(14)}
    for step_id, step in REGISTRY.items():
        assert step.id == step_id
        assert isinstance(step.name, str) and step.name
        assert isinstance(step.depends_on, tuple)
        assert callable(step.run)
