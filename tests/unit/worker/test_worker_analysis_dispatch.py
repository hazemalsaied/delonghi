"""Vérifie que le worker d'analyse distingue les trois travaux qu'un job peut porter.

Un même événement `ingestion.requested` réveille `worker-analysis` pour trois choses
différentes : une ingestion neuve (toute la séquence A), une correction faite en revue
(seulement ce qu'elle invalide, puis retour à la revue — SEQ-06), et une relance ciblée
hors revue (ces étapes-là, sans toucher à l'état du document).

Les confondre coûte cher, et c'est ce que ces tests interdisent :

- `run_analysis` exécute **toutes** les étapes non `skipped` de P0 à P8 quel que soit
  leur statut. Pour une rectification de couverture, cela repaierait P1, P3, P4, P5 et
  P8 (NFR-01, USE-06) et P6 réécrirait une TDM corrigée à la main (GEN-15).
- `run_analysis` fait aussi passer le document à `analysis_running`, transition que le
  §5.3 refuse depuis `completed` : le worker échouerait sur toute relance d'un document
  terminé.

Aucun appel réseau (QA-06) : tout passe par les faux de `tests/fakes/`.
"""

from __future__ import annotations

import pytest

from delonghi.core.errors import JobNotFoundError, NothingToAnalyseError
from delonghi.core.models import (
    CoverOperation,
    CoverRectification,
    DocumentState,
    Provenance,
    StepStatus,
)
from delonghi.worker.analysis import analyse_or_resume, awaits_analysis
from tests.unit.worker.world import SLUG, make_job, make_world


def _schedule(world, steps: list[str], *, request: dict | None = None, job_id: str = "job-1"):
    """Marque des étapes comme le fait l'API : `scheduled`, avec leurs paramètres."""
    job = world.job(job_id)
    now = world.clock.now()
    world.store.save_job(
        job.model_copy(
            update={
                "steps": [
                    entry.model_copy(
                        update={
                            "status": StepStatus.SCHEDULED,
                            "scheduled_for": now,
                            "request": request if entry.step in steps else entry.request,
                        }
                    )
                    if entry.step in steps
                    else entry
                    for entry in job.steps
                ]
            }
        )
    )


def _complete(world, slug: str = SLUG) -> None:
    book = world.book(slug)
    world.store.save_book(book.model_copy(update={"state": DocumentState.COMPLETED}))


def test_a_fresh_document_runs_the_whole_analysis() -> None:
    """Vérifie SEQ-01 : un document jamais analysé déclenche bien toute la séquence A."""
    world = make_world(book_state=DocumentState.ANALYSIS_PENDING)

    analyse_or_resume(world.ctx, "job-1")

    assert world.log == ["P0", "P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8"]


def test_a_failed_analysis_can_be_restarted() -> None:
    """Vérifie SEQ-01 : une séquence A en échec peut repartir, contrairement à une
    relance ciblée, qui ne concerne pas un document resté en analyse."""
    world = make_world(book_state=DocumentState.FAILED)

    assert awaits_analysis(world.job(), world.book()) is True


def test_a_targeted_rerun_runs_only_the_scheduled_steps() -> None:
    """Vérifie STEP-09, NFR-01, USE-06 : une relance ciblée n'exécute que les étapes
    marquées — pas toute la séquence A, dont cinq étapes appellent un modèle."""
    world = make_world(book_state=DocumentState.ANALYSIS_PENDING)
    world.ctx.runner.run_analysis("job-1")
    world.log.clear()
    _complete(world)
    _schedule(world, ["P2"])

    analyse_or_resume(world.ctx, "job-1")

    assert world.log == ["P2"]


def test_a_targeted_rerun_on_a_completed_document_does_not_fail() -> None:
    """Vérifie SEQ-12 : relancer une étape sur un document terminé ne tente pas la
    transition `completed` → `analysis_running`, que le §5.3 refuse (le document
    terminé ne repart qu'en nouvelle version).

    C'est le défaut qui faisait échouer le worker sur le cas le plus courant : une
    rectification de couverture après coup.
    """
    world = make_world(book_state=DocumentState.ANALYSIS_PENDING)
    world.ctx.runner.run_analysis("job-1")
    _complete(world)
    world.log.clear()
    _schedule(world, ["P2"])

    report = analyse_or_resume(world.ctx, "job-1")

    assert world.book().state is DocumentState.COMPLETED
    assert report.state is DocumentState.COMPLETED
    assert [outcome.status for outcome in report.outcomes] == [StepStatus.DONE]


def test_a_review_edit_runs_what_it_invalidated_and_returns_to_the_review() -> None:
    """Vérifie SEQ-06 : une correction faite en revue relance ce qu'elle invalide, puis
    le document attend de nouveau la validation — il ne part pas en génération."""
    world = make_world(book_state=DocumentState.ANALYSIS_PENDING)
    world.ctx.runner.run_analysis("job-1")
    assert world.book().state is DocumentState.AWAITING_VALIDATION
    world.log.clear()
    _schedule(world, ["P7", "P8"])

    analyse_or_resume(world.ctx, "job-1")

    assert world.log == ["P7", "P8"]
    assert world.book().state is DocumentState.AWAITING_VALIDATION


def test_a_job_with_nothing_scheduled_is_refused_explicitly() -> None:
    """Vérifie SEQ-01 : un job sans séquence A à exécuter et sans étape marquée est une
    erreur nommée, et non une exécution silencieuse de toute l'analyse."""
    world = make_world(book_state=DocumentState.ANALYSIS_PENDING)
    world.ctx.runner.run_analysis("job-1")
    _complete(world)
    world.log.clear()

    with pytest.raises(NothingToAnalyseError):
        analyse_or_resume(world.ctx, "job-1")
    assert world.log == []


def test_an_unknown_job_is_refused() -> None:
    """Vérifie SEQ-01 : un identifiant de job inconnu est une erreur typée."""
    world = make_world()

    with pytest.raises(JobNotFoundError):
        analyse_or_resume(world.ctx, "job-absent")


# --------------------------------------------------------------------------- #
# Rectification de couverture : P2-04, P2-05, SCH-10                          #
# --------------------------------------------------------------------------- #

RECTIFICATION = CoverRectification(operation=CoverOperation.SELECT_PAGE, page=4)


def test_a_cover_rectification_is_applied_from_the_step_request() -> None:
    """Vérifie P2-04, P2-05, SCH-10 : le worker applique réellement la rectification
    portée par l'étape, au lieu de rejouer le comportement par défaut de P2.

    On vérifie **la couverture**, et non seulement que P2 n'a pas tourné : une assertion
    sur le seul `log` passerait sur une rectification ratée (c'est le faux vert relevé
    en revue). `cover_ops.rectify` n'est pas une `Step` — elle ne peut pas passer par
    `orchestrator.run_steps`, comme une traduction ad hoc — d'où un `log` vide.
    """
    world = make_world(book_state=DocumentState.ANALYSIS_PENDING)
    world.ctx.ports.storage.write(UPLOAD_URI, b"\x89PNG fake cover")
    world.ctx.runner.run_analysis("job-1")
    _complete(world)
    world.log.clear()
    _schedule(world, ["P2"], request=UPLOADED.model_dump(mode="json"))

    report = analyse_or_resume(world.ctx, "job-1")

    assert world.log == []
    assert [outcome.status for outcome in report.outcomes] == [StepStatus.DONE]
    cover = world.book().cover
    assert cover is not None, "la rectification n'a pas posé de couverture (P2-04)"
    assert cover.source is Provenance.MANUAL
    assert cover.rectification is not None
    assert cover.rectification.operation is CoverOperation.UPLOAD


UPLOAD_URI = f"runs/{SLUG}/cover-upload.png"
UPLOADED = CoverRectification(operation=CoverOperation.UPLOAD, upload_uri=UPLOAD_URI)


def test_an_applied_rectification_is_not_replayed() -> None:
    """Vérifie SCH-10, P2-05 : une rectification **réussie** est retirée de l'étape.

    Sans cela, la reprise par Cloud Scheduler (SCH-05) ou un second événement
    réappliquerait la même rectification indéfiniment.

    L'opération choisie est `upload`, la seule qui n'ait besoin ni du PDF source ni d'un
    rendu de page : ce test porte sur le cycle de vie de la demande, pas sur le rendu.
    """
    world = make_world(book_state=DocumentState.ANALYSIS_PENDING)
    world.ctx.ports.storage.write(UPLOAD_URI, b"\x89PNG fake cover")
    world.ctx.runner.run_analysis("job-1")
    _complete(world)
    _schedule(world, ["P2"], request=UPLOADED.model_dump(mode="json"))

    analyse_or_resume(world.ctx, "job-1")

    step = next(entry for entry in world.job().steps if entry.step == "P2")
    assert step.status is StepStatus.DONE, step.error
    assert step.request is None


def test_a_failed_rectification_is_recorded_as_failed() -> None:
    """Vérifie STEP-07 : une rectification qui échoue laisse l'étape `failed`, avec son
    code d'erreur — et non `scheduled` avec une date passée, que la reprise de Cloud
    Scheduler rejouerait à chaque fenêtre creuse.

    Ici l'échec est garanti : le document n'a aucun PDF source dans le stockage, donc le
    rendu de la page demandée ne peut pas aboutir.
    """
    world = make_world(book_state=DocumentState.ANALYSIS_PENDING)
    world.ctx.runner.run_analysis("job-1")
    _complete(world)
    _schedule(world, ["P2"], request=RECTIFICATION.model_dump(mode="json"))

    report = analyse_or_resume(world.ctx, "job-1")

    step = next(entry for entry in world.job().steps if entry.step == "P2")
    assert step.status is StepStatus.FAILED
    assert step.error is not None
    assert step.error.code
    # Le `request` est conservé sur un échec : il documente ce qui a été tenté.
    assert step.request is not None
    assert [outcome.status for outcome in report.outcomes] == [StepStatus.FAILED]


def test_a_cover_rectification_during_review_returns_to_the_review() -> None:
    """Vérifie SEQ-06, P2-07 : une couverture corrigée pendant la revue ramène le
    document à la revue, comme toute autre correction qui y est faite."""
    world = make_world(book_state=DocumentState.ANALYSIS_PENDING)
    world.ctx.ports.storage.write(UPLOAD_URI, b"\x89PNG fake cover")
    world.ctx.runner.run_analysis("job-1")
    assert world.book().state is DocumentState.AWAITING_VALIDATION
    _schedule(world, ["P2"], request=UPLOADED.model_dump(mode="json"))

    analyse_or_resume(world.ctx, "job-1")

    assert world.book().state is DocumentState.AWAITING_VALIDATION


def test_a_rectification_combined_with_another_rerun_is_not_lost() -> None:
    """Vérifie P2-04, P2-05 : corriger la couverture **et** autre chose dans la même
    revue applique bien la rectification, et relance les autres étapes.

    C'est le cas de la personne qui passe par l'écran de couverture (UI-15) puis par
    celui de la TDM (UI-14) : P2 et P7/P8 se retrouvent marquées ensemble. Si la
    rectification n'était appliquée que lorsque P2 est seule, `CoverStep` tournerait à
    sa place — en ignorant le `request`, voire en se déclarant `skipped` sur une
    couverture déjà `manual` — et le choix de la personne disparaîtrait sans erreur.
    """
    world = make_world(book_state=DocumentState.ANALYSIS_PENDING)
    world.ctx.ports.storage.write(UPLOAD_URI, b"\x89PNG fake cover")
    world.ctx.runner.run_analysis("job-1")
    _complete(world)
    world.log.clear()
    _schedule(world, ["P2", "P3"], request=UPLOADED.model_dump(mode="json"))

    report = analyse_or_resume(world.ctx, "job-1")

    # P2 n'est pas exécutée comme étape : la rectification a pris sa place.
    assert world.log == ["P3"]
    assert {outcome.step for outcome in report.outcomes} == {"P2", "P3"}
    cover = world.book().cover
    assert cover is not None
    assert cover.source is Provenance.MANUAL


def test_a_second_rectification_is_applied_on_an_already_manual_cover() -> None:
    """Vérifie P2-04, P2-07 : une deuxième rectification s'applique bien, alors que
    `CoverStep` se déclare `skipped` dès qu'une couverture `manual` existe.

    Sans ce contournement, la première rectification serait la seule possible : toutes
    les suivantes seraient des non-événements définitifs.
    """
    world = make_world(book_state=DocumentState.ANALYSIS_PENDING)
    storage = world.ctx.ports.storage
    storage.write(UPLOAD_URI, b"\x89PNG first cover")
    second_uri = f"runs/{SLUG}/cover-second.png"
    storage.write(second_uri, b"\x89PNG second cover")
    world.ctx.runner.run_analysis("job-1")
    _complete(world)

    _schedule(world, ["P2"], request=UPLOADED.model_dump(mode="json"))
    analyse_or_resume(world.ctx, "job-1")
    first = world.book().cover
    assert first is not None
    assert first.source is Provenance.MANUAL

    second = CoverRectification(operation=CoverOperation.UPLOAD, upload_uri=second_uri)
    _schedule(world, ["P2"], request=second.model_dump(mode="json"))
    report = analyse_or_resume(world.ctx, "job-1")

    assert [outcome.status for outcome in report.outcomes] == [StepStatus.DONE]
    applied = world.book().cover
    assert applied is not None
    assert applied.rectification is not None
    assert applied.rectification.upload_uri == second_uri


@pytest.mark.parametrize("jobs", [[make_job("job-1"), make_job("job-2", slug="autre-0a1b2c3d")]])
def test_each_job_is_dispatched_on_its_own_state(jobs) -> None:
    """Vérifie ARCH-42 : deux jobs d'un même lot sont orientés chacun selon l'état de
    son document, et non selon celui du premier."""
    world = make_world(jobs=jobs, book_state=DocumentState.ANALYSIS_PENDING)

    analyse_or_resume(world.ctx, "job-1")
    assert world.book(SLUG).state is DocumentState.AWAITING_VALIDATION
    assert world.book("autre-0a1b2c3d").state is DocumentState.ANALYSIS_PENDING
