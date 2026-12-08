"""Vérifie P11-07, STEP-09, NFR-ML-01 : une traduction demandée par l'API est exécutée
telle quelle par le Cloud Run Job de génération, puis les étapes aval invalidées sont
régénérées.

La demande (`node_id`, `target_lang`, `profile_id`) voyage par l'environnement du Job
(`DELONGHI_TRANSLATE_NODE`/`_LANG`/`_PROFILE`, ADR-031) : un Cloud Run Job ne voit
jamais le payload de l'événement. Le worker doit alors appeler `translate_target`
(P11-07, cible unique) avec exactement ce qui a été demandé, et non `TranslateStep.run`
qui traduirait tout le document vers les cibles par défaut (P11-03).

Aucun modèle n'est appelé (QA-06) : `translate_target` est remplacé par un double qui
note ses arguments.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import pytest

from delonghi.core.models import DocumentState, LlmSchedule, StepStatus
from delonghi.core.models.enums import TranslationTargetType
from delonghi.core.models.provenance import GeneratedBy
from delonghi.core.models.translation import Translation
from delonghi.worker import generation as generation_module
from delonghi.worker.context import translation_request
from delonghi.worker.generation import generate_or_defer
from delonghi.worker.resume import due_job_ids
from tests.unit.worker.world import SLUG, WorkerWorld, make_job, make_world, pricing_grid

REAL_DEPENDS = {
    "P9": ("P3", "P5", "P7", "P8"),
    "P10": ("P3", "P6", "P9"),
    "P11": ("P3", "P6", "P9", "P10"),
    "P12": ("P5", "P7", "P8"),
    "P13": ("P3", "P5", "P6", "P7", "P9", "P10", "P11", "P12"),
}
"""Dépendances réelles des étapes de la séquence B (`src/delonghi/core/steps/`).

P13 dépend de P11 : après une retraduction, l'export est périmé (STEP-09). P12 n'en
dépend pas, ce que ce graphe rend vérifiable au lieu de le supposer.
"""


@dataclass
class TranslateTargetSpy:
    """Double de `translate_target` (P11-07) : note ses arguments, n'appelle aucun modèle."""

    calls: list[tuple[str, str, str]] = field(default_factory=list)

    def __call__(
        self, ctx: Any, target_id: str, target_lang: str, profile_id: str = "default"
    ) -> Translation:
        self.calls.append((target_id, target_lang, profile_id))
        return Translation(
            id=f"tr-{target_lang}",
            target_type=TranslationTargetType.SUMMARY,
            target_id=target_id,
            source_lang="fra",
            target_lang=target_lang,
            text="traduit",
            profile_id=profile_id,
            generated_by=GeneratedBy(
                provider="fake", model="fake-model", prompt_version="translate@1"
            ),
        )


@pytest.fixture
def spy(monkeypatch: pytest.MonkeyPatch) -> TranslateTargetSpy:
    double = TranslateTargetSpy()
    monkeypatch.setattr(generation_module, "translate_target", double)
    return double


def _world_with_targeted_step(
    step: str = "P11",
    *,
    request: dict[str, object] | None = None,
    llm_schedule: LlmSchedule = LlmSchedule.NOW,
    pricing: object = None,
) -> WorkerWorld:
    """Un document terminé dont la seule étape `step` a été replanifiée par l'API.

    `request` est écrit sur le `JobStep`, exactement comme le fait
    `POST /books/{slug}/translations` via `mark_scheduled` (SCH-10).
    """
    world = make_world(
        jobs=[make_job(llm_schedule=llm_schedule)],
        book_state=DocumentState.COMPLETED,
        depends=REAL_DEPENDS,
        pricing_grid=pricing,  # type: ignore[arg-type]
    )
    job = world.job()
    steps = [
        entry.model_copy(
            update={
                "status": StepStatus.SCHEDULED,
                "scheduled_for": world.clock.now(),
                "request": request,
            }
        )
        if entry.step == step
        else entry.model_copy(update={"status": StepStatus.DONE})
        for entry in job.steps
    ]
    world.store.save_job(job.model_copy(update={"steps": steps}))
    return world


PEAK = datetime(2026, 1, 5, 2, 0, tzinfo=UTC)
"""Heure pleine DeepSeek (01:00-04:00 UTC en semaine, `config/pricing.yaml`)."""

OFF_PEAK = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)
"""Heure creuse : la fenêtre que Cloud Scheduler déclenche (SCH-05)."""

REQUEST = {"node_id": "n1", "target_lang": "eng", "profile_id": "profil-1"}
"""Ce que `POST /books/{slug}/translations` persiste sur l'étape (SCH-10)."""


def _status_of(world: WorkerWorld, step: str) -> StepStatus:
    return next(entry.status for entry in world.job().steps if entry.step == step)


# --- la demande est lue sur le `JobStep` (SCH-10) ----------------------------------------------


def test_the_translation_request_is_read_from_the_job_step() -> None:
    """Vérifie SCH-10, P11-07 : le worker retrouve le nœud, la langue et le profil
    demandés sur l'étape elle-même — le seul support qui survive à un report."""
    world = _world_with_targeted_step(request=REQUEST)

    request = translation_request(world.job(), "P11")

    assert request is not None
    assert (request.node_id, request.target_lang, request.profile_id) == ("n1", "eng", "profil-1")


@pytest.mark.parametrize(
    "partial",
    [{"target_lang": "eng"}, {"node_id": "n1"}, {}],
)
def test_an_incomplete_translation_request_is_no_request_at_all(
    partial: dict[str, object],
) -> None:
    """Vérifie P11-07 : sans nœud ou sans langue cible, il n'y a pas de cible unique à
    traduire ; le worker ne doit pas inventer la moitié manquante."""
    world = _world_with_targeted_step(request=partial or None)

    assert translation_request(world.job(), "P11") is None


def test_a_step_without_a_request_means_no_targeted_translation() -> None:
    """Vérifie SCH-10 : une étape planifiée dans le cours normal d'une séquence ne porte
    aucune demande, et ne doit pas être prise pour une traduction ciblée."""
    world = _world_with_targeted_step()

    assert world.job().steps[0].request is None
    assert translation_request(world.job(), "P11") is None


# --- P11-07 : seule la cible demandée est traduite ---------------------------------------------


def test_a_targeted_translation_translates_only_the_requested_target(
    spy: TranslateTargetSpy, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vérifie P11-07 : le worker appelle la traduction de cible unique avec le nœud, la
    langue et le profil demandés — pas `TranslateStep.run`, qui traduirait tout le
    document vers les cibles par défaut (P11-03)."""
    world = _world_with_targeted_step(request=REQUEST)

    generate_or_defer(world.ctx, "job-1")

    assert spy.calls == [("n1", "eng", "profil-1")]
    assert "P11" not in world.log


def test_a_targeted_translation_without_a_profile_uses_the_default_profile(
    spy: TranslateTargetSpy, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vérifie P11-07 : le profil est facultatif dans la demande ; son absence vaut le
    profil `default`, jamais un profil vide."""
    world = _world_with_targeted_step(request={"node_id": "n1", "target_lang": "eng"})

    generate_or_defer(world.ctx, "job-1")

    assert spy.calls == [("n1", "eng", "default")]


def test_a_targeted_translation_marks_its_step_done_and_keeps_the_document_completed(
    spy: TranslateTargetSpy, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vérifie P11-07, GEN-12 : la traduction ciblée termine l'étape P11 et ne fait pas
    régresser un document déjà terminé."""
    world = _world_with_targeted_step(request=REQUEST)

    generate_or_defer(world.ctx, "job-1")

    assert _status_of(world, "P11") is StepStatus.DONE
    assert world.book(SLUG).state is DocumentState.COMPLETED


def test_an_unsupported_target_language_fails_the_step_without_crashing_the_job(
    spy: TranslateTargetSpy, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vérifie NFR-ML-01, P11-07 : une langue hors `fra`/`eng`/`ara` est refusée ;
    l'étape est marquée `failed` et aucune traduction n'est produite, sans exception
    remontée au conteneur."""
    world = _world_with_targeted_step(request={**REQUEST, "target_lang": "deu"})

    generate_or_defer(world.ctx, "job-1")

    assert spy.calls == []
    assert _status_of(world, "P11") is StepStatus.FAILED


def test_a_failed_targeted_translation_is_not_retried_for_ever(
    spy: TranslateTargetSpy, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vérifie SCH-05, NFR-ML-01 : une demande définitivement invalide ne doit pas rester
    `scheduled` et due, sinon chaque passe de reprise Cloud Scheduler la réexécute
    indéfiniment."""
    world = _world_with_targeted_step(request={**REQUEST, "target_lang": "deu"})

    generate_or_defer(world.ctx, "job-1")

    assert due_job_ids(world.ctx) == []


# --- STEP-09 : les étapes aval invalidées sont régénérées --------------------------------------


def test_downstream_steps_are_regenerated_after_a_targeted_translation(
    spy: TranslateTargetSpy, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vérifie STEP-09 : réexécuter P11 périme ses dépendants ; l'export P13 est donc
    régénéré dans la foulée, sinon le document resterait annoncé `completed` avec des
    exports périmés."""
    world = _world_with_targeted_step(request=REQUEST)

    generate_or_defer(world.ctx, "job-1")

    assert "P13" in world.log
    assert _status_of(world, "P13") is StepStatus.DONE
    assert world.book(SLUG).state is DocumentState.COMPLETED


def test_a_stale_export_is_never_announced_as_up_to_date(
    spy: TranslateTargetSpy, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vérifie STEP-09 : après une retraduction, l'export P13 est périmé ; il doit donc
    être régénéré, ou cesser d'être annoncé `done` — jamais rester `done` avec un
    contenu antérieur à la traduction (le ticket autorise les deux issues)."""
    world = _world_with_targeted_step(request=REQUEST)

    generate_or_defer(world.ctx, "job-1")

    assert "P13" in world.log or _status_of(world, "P13") is not StepStatus.DONE


def test_an_orchestrated_targeted_rerun_also_regenerates_its_downstream_steps() -> None:
    """Vérifie STEP-09 : la régénération aval ne dépend pas de la traduction ciblée — une
    réexécution ordinaire de P11 par l'orchestrateur périme aussi P13."""
    world = _world_with_targeted_step()

    generate_or_defer(world.ctx, "job-1")

    assert world.log[0] == "P11"
    assert "P13" in world.log
    assert _status_of(world, "P13") is StepStatus.DONE


def test_a_targeted_rerun_without_any_dependent_regenerates_nothing_else() -> None:
    """Vérifie STEP-09 : seules les étapes réellement invalidées sont relancées ; P13
    n'a aucun dépendant, donc rien d'autre ne tourne."""
    world = _world_with_targeted_step("P13")

    generate_or_defer(world.ctx, "job-1")

    assert world.log == ["P13"]


def test_a_targeted_translation_does_not_rerun_an_independent_step(
    spy: TranslateTargetSpy, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vérifie STEP-09, NFR-01 : P12 ne dépend pas de P11 ; une retraduction ne doit pas
    refaire le découpage en chunks, qui n'est pas périmé."""
    world = _world_with_targeted_step(request=REQUEST)

    generate_or_defer(world.ctx, "job-1")

    assert "P12" not in world.log


def test_the_copied_dependency_graph_still_matches_the_real_steps() -> None:
    """Vérifie STEP-09 : `REAL_DEPENDS` reflète toujours les vraies dépendances.

    Sans ce garde-fou, une dépendance ajoutée demain à P12 laisserait le test
    « P12 n'est pas rejoué » au vert tout en décrivant un graphe faux : il
    vérifierait alors une fiction, pas le système.
    """
    from delonghi.core.steps import REGISTRY
    from delonghi.core.steps.registry import register_all

    register_all()
    real = {step_id: REGISTRY[step_id].depends_on for step_id in REAL_DEPENDS}

    assert real == REAL_DEPENDS


# --- SCH-10 : la demande survit au report heures creuses ---------------------------------------


def test_a_deferred_targeted_translation_keeps_its_request() -> None:
    """Vérifie SCH-10, SCH-03 : reportée en heures pleines, l'étape garde sa demande.

    P11 appelle un modèle, donc SCH-03 impose le report pour un job `off_peak`. Si la
    demande ne survivait pas, la reprise retraduirait les cibles par défaut.
    """
    world = _world_with_targeted_step(
        request=REQUEST, llm_schedule=LlmSchedule.OFF_PEAK, pricing=pricing_grid()
    )
    world.clock.set(PEAK)

    generate_or_defer(world.ctx, "job-1")

    step = next(entry for entry in world.job().steps if entry.step == "P11")
    assert step.status is StepStatus.SCHEDULED
    assert step.request == REQUEST
    assert world.log == []


def test_the_scheduler_resume_translates_the_requested_target_not_the_defaults(
    spy: TranslateTargetSpy,
) -> None:
    """Vérifie SCH-10, SCH-05, P11-07 : la reprise traduit **la cible demandée**.

    C'est le défaut que SCH-10 ferme : la reprise Cloud Scheduler ne voit que le job,
    donc sans demande persistée elle retombait sur `TranslateStep.run`, c'est-à-dire
    la passe complète du document vers les langues par défaut (P11-03) — la cible
    demandée n'était jamais traduite, et une traduction complète était facturée.
    """
    world = _world_with_targeted_step(
        request=REQUEST, llm_schedule=LlmSchedule.OFF_PEAK, pricing=pricing_grid()
    )
    world.clock.set(PEAK)
    generate_or_defer(world.ctx, "job-1")
    assert due_job_ids(world.ctx) == []

    # La fenêtre creuse s'ouvre : Cloud Scheduler reprend les étapes dues (SCH-05).
    world.clock.set(OFF_PEAK)
    assert due_job_ids(world.ctx) == ["job-1"]
    generate_or_defer(world.ctx, "job-1")

    assert spy.calls == [("n1", "eng", "profil-1")]
    assert "P11" not in world.log
