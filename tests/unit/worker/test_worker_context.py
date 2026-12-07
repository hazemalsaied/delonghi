"""Tests de `delonghi.worker.context` : assemblage du contexte, flush du traceur et
partitionnement des tâches Cloud Run (ARCH-07, ARCH-41, ARCH-42, OBS-12).

`worker_context()` n'est jamais exécuté sur de vrais adaptateurs GCP : `gcp_runtime`
est remplacé par un double qui rend un `GcpRuntime` monté sur les faux (QA-06).
"""

from __future__ import annotations

import pytest

from delonghi.adapters.registry import GcpRuntime
from delonghi.core.config import load_config
from delonghi.core.container import build_ports
from delonghi.core.models import DocumentState, StepStatus
from delonghi.core.orchestrator import StepOutcome
from delonghi.core.sequences import SequenceReport, SequenceRunner
from delonghi.worker import context as worker_context_module
from delonghi.worker.context import job_ids, run_each, task_share, worker_context
from tests.fakes import fake_registry
from tests.fakes.tracer import FakeTracer
from tests.unit.worker.world import make_job, make_world

# --- worker_context : assemblage et flush du traceur (ARCH-07, OBS-12) -------------------------


def _fake_runtime() -> GcpRuntime:
    """Un `GcpRuntime` identique en forme à celui de `gcp_runtime()`, sur les faux."""
    config = load_config()
    ports = build_ports(config, fake_registry())
    assert isinstance(ports.tracer, FakeTracer)
    return GcpRuntime(
        config=config,
        ports=ports,
        project_id="delonghi-test",
        runs_bucket="delonghi-runs-test",
    )


def _patched_runtime(monkeypatch: pytest.MonkeyPatch) -> GcpRuntime:
    runtime = _fake_runtime()
    monkeypatch.setattr(worker_context_module, "gcp_runtime", lambda: runtime)
    return runtime


def test_worker_context_flushes_the_tracer_on_the_normal_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vérifie OBS-12 : `worker_context()` appelle `Tracer.flush()` à la sortie du bloc,
    pour que le conteneur n'emporte pas ses observations non envoyées."""
    runtime = _patched_runtime(monkeypatch)
    tracer = runtime.ports.tracer
    assert isinstance(tracer, FakeTracer)

    with worker_context():
        assert tracer.flush_count == 0

    assert tracer.flush_count == 1


def test_worker_context_flushes_the_tracer_even_when_the_block_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vérifie OBS-12 : le `flush()` a lieu aussi quand le job échoue — l'exception est
    propagée, mais après l'envoi du tampon."""
    runtime = _patched_runtime(monkeypatch)
    tracer = runtime.ports.tracer
    assert isinstance(tracer, FakeTracer)

    with pytest.raises(RuntimeError, match="job failed"), worker_context():
        raise RuntimeError("job failed")

    assert tracer.flush_count == 1


def test_worker_context_exposes_the_gcp_ports_config_and_project(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vérifie ARCH-07 : le point d'entrée des Cloud Run Jobs exécute le noyau avec les
    adaptateurs fournis par `gcp_runtime()` — mêmes ports, même configuration, même
    projet — et expose un `SequenceRunner` câblé sur ces ports."""
    runtime = _patched_runtime(monkeypatch)

    with worker_context() as ctx:
        assert ctx.ports is runtime.ports
        assert ctx.config is runtime.config
        assert ctx.project_id == runtime.project_id
        assert isinstance(ctx.runner, SequenceRunner)
        assert ctx.runner.orchestrator.ports is runtime.ports


# --- task_share : une tâche par document (ARCH-42) ---------------------------------------------


def test_task_share_returns_everything_outside_cloud_run() -> None:
    """Vérifie ARCH-42 : sans variables Cloud Run (exécution locale, une seule tâche),
    la part de la tâche est la totalité des documents."""
    assert task_share(["a", "b", "c"]) == ["a", "b", "c"]


def test_task_share_gives_one_document_per_task(monkeypatch: pytest.MonkeyPatch) -> None:
    """Vérifie ARCH-42 : avec autant de tâches que de documents, chaque tâche reçoit
    exactement un document, et la réunion des parts couvre le batch sans doublon."""
    items = ["a", "b", "c", "d"]
    monkeypatch.setenv("CLOUD_RUN_TASK_COUNT", "4")
    shares = []
    for index in range(4):
        monkeypatch.setenv("CLOUD_RUN_TASK_INDEX", str(index))
        shares.append(task_share(items))

    assert shares == [["a"], ["b"], ["c"], ["d"]]
    assert sorted(item for share in shares for item in share) == items


def test_task_share_spreads_the_batch_when_tasks_are_fewer_than_documents(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vérifie ARCH-42 : avec moins de tâches que de documents, les parts restent
    disjointes et leur réunion est le batch entier (aucun document traité deux fois,
    aucun oublié)."""
    items = [f"job-{i}" for i in range(7)]
    monkeypatch.setenv("CLOUD_RUN_TASK_COUNT", "3")
    shares = []
    for index in range(3):
        monkeypatch.setenv("CLOUD_RUN_TASK_INDEX", str(index))
        shares.append(task_share(items))

    assert [len(share) for share in shares] == [3, 2, 2]
    assert sorted(item for share in shares for item in share) == sorted(items)
    assert len({item for share in shares for item in share}) == len(items)


def test_task_share_is_empty_for_a_task_without_document(monkeypatch: pytest.MonkeyPatch) -> None:
    """Vérifie ARCH-42 : plus de tâches que de documents — les tâches en trop reçoivent
    une part vide (borne haute du partitionnement) au lieu de rejouer un document."""
    monkeypatch.setenv("CLOUD_RUN_TASK_COUNT", "3")
    monkeypatch.setenv("CLOUD_RUN_TASK_INDEX", "2")
    assert task_share(["a", "b"]) == []


def test_task_share_of_an_empty_batch_is_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    """Vérifie ARCH-42 : un batch vide donne une part vide, sans erreur."""
    monkeypatch.setenv("CLOUD_RUN_TASK_COUNT", "2")
    monkeypatch.setenv("CLOUD_RUN_TASK_INDEX", "1")
    assert task_share([]) == []


@pytest.mark.parametrize(("index", "count"), [("3", "3"), ("-1", "3"), ("2", "1")])
def test_task_share_refuses_an_index_outside_the_task_range(
    monkeypatch: pytest.MonkeyPatch, index: str, count: str
) -> None:
    """Vérifie ARCH-42 : bornes de `CLOUD_RUN_TASK_INDEX` (0 à `COUNT - 1`) — hors de cet
    intervalle, la tâche échoue au lieu de traiter une part fausse."""
    monkeypatch.setenv("CLOUD_RUN_TASK_COUNT", count)
    monkeypatch.setenv("CLOUD_RUN_TASK_INDEX", index)
    with pytest.raises(ValueError, match="CLOUD_RUN_TASK_INDEX"):
        task_share(["a", "b", "c"])


def test_task_share_accepts_the_boundary_indexes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Vérifie ARCH-42 : les index extrêmes valides (0 et `COUNT - 1`) sont acceptés."""
    monkeypatch.setenv("CLOUD_RUN_TASK_COUNT", "3")
    monkeypatch.setenv("CLOUD_RUN_TASK_INDEX", "0")
    assert task_share(["a", "b", "c"]) == ["a"]
    monkeypatch.setenv("CLOUD_RUN_TASK_INDEX", "2")
    assert task_share(["a", "b", "c"]) == ["c"]


def test_task_share_refuses_a_non_integer_task_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    """Vérifie ARCH-42 : une variable Cloud Run illisible est une erreur explicite, pas
    un repli silencieux sur « une seule tâche »."""
    monkeypatch.setenv("CLOUD_RUN_TASK_INDEX", "first")
    with pytest.raises(ValueError, match="must be an integer"):
        task_share(["a"])


# --- job_ids : expansion du batch (ARCH-42) ----------------------------------------------------


def test_job_ids_reads_the_explicit_list(monkeypatch: pytest.MonkeyPatch) -> None:
    """Vérifie ARCH-42 : `DELONGHI_JOB_IDS` fournit directement la liste des jobs,
    séparateurs et espaces superflus tolérés."""
    world = make_world()
    monkeypatch.setenv("DELONGHI_JOB_IDS", " job-1 , job-2 ,, job-3 ")
    assert job_ids(world.ctx) == ["job-1", "job-2", "job-3"]


def test_job_ids_expands_a_batch_from_the_state_store(monkeypatch: pytest.MonkeyPatch) -> None:
    """Vérifie ARCH-42 : `DELONGHI_BATCH_ID` est étendu en la liste triée des jobs de ce
    batch, pour que N tâches lancées sur le même batch se partagent les documents."""
    world = make_world(
        jobs=[
            make_job("job-b", slug="b-doc-00000002", batch_id="batch-1"),
            make_job("job-a", slug="a-doc-00000001", batch_id="batch-1"),
            make_job("job-other", slug="c-doc-00000003", batch_id="batch-2"),
            make_job("job-none", slug="d-doc-00000004"),
        ]
    )
    monkeypatch.setenv("DELONGHI_BATCH_ID", "batch-1")

    assert job_ids(world.ctx) == ["job-a", "job-b"]


def test_job_ids_prefers_the_explicit_list_over_the_batch(monkeypatch: pytest.MonkeyPatch) -> None:
    """Vérifie ARCH-42 : une liste explicite l'emporte sur l'identifiant de batch."""
    world = make_world(jobs=[make_job("job-1", batch_id="batch-1")])
    monkeypatch.setenv("DELONGHI_JOB_IDS", "job-1")
    monkeypatch.setenv("DELONGHI_BATCH_ID", "batch-1")
    assert job_ids(world.ctx) == ["job-1"]


def test_job_ids_is_empty_without_any_variable() -> None:
    """Vérifie ARCH-42 : sans `DELONGHI_JOB_IDS` ni `DELONGHI_BATCH_ID`, il n'y a rien à
    traiter (le point d'entrée se contente d'un avertissement)."""
    world = make_world(jobs=[make_job("job-1", batch_id="batch-1")])
    assert job_ids(world.ctx) == []


def test_job_ids_of_an_unknown_batch_is_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    """Vérifie ARCH-42 : un batch sans job connu rend une liste vide, sans erreur."""
    world = make_world(jobs=[make_job("job-1", batch_id="batch-1")])
    monkeypatch.setenv("DELONGHI_BATCH_ID", "batch-absent")
    assert job_ids(world.ctx) == []


# --- run_each : isolation des échecs (ARCH-41, ARCH-42) ----------------------------------------


def _report(
    state: DocumentState = DocumentState.COMPLETED, outcomes: list[StepOutcome] | None = None
) -> SequenceReport:
    """Un vrai `SequenceReport` : `run_each` lit `state` **et** `outcomes`, car une
    réexécution ciblée ne change jamais `Book.state` et ne signale son échec que là."""
    return SequenceReport(state=state, outcomes=outcomes or [])


def test_run_each_runs_every_id_and_reports_no_failure() -> None:
    """Vérifie ARCH-42 : chaque document de la part de la tâche est traité, et sans
    échec `run_each` renvoie 0."""
    seen: list[str] = []

    def run(job_id: str) -> SequenceReport:
        seen.append(job_id)
        return _report()

    assert run_each(["job-1", "job-2"], "analysis", run) == 0
    assert seen == ["job-1", "job-2"]


def test_run_each_isolates_a_failure_from_the_rest_of_the_batch() -> None:
    """Vérifie ARCH-42 : l'échec d'un document n'abandonne pas les autres documents de
    la même part ; le nombre d'échecs est renvoyé pour le code de sortie du job."""
    seen: list[str] = []

    def run(job_id: str) -> SequenceReport:
        seen.append(job_id)
        if job_id == "job-2":
            raise RuntimeError("boom")
        return _report()

    assert run_each(["job-1", "job-2", "job-3"], "analysis", run) == 1
    assert seen == ["job-1", "job-2", "job-3"]


def test_run_each_counts_every_failure() -> None:
    """Vérifie ARCH-42 : tous les échecs sont comptés, pas seulement le premier."""

    def run(job_id: str) -> SequenceReport:
        raise RuntimeError(job_id)

    assert run_each(["job-1", "job-2"], "generation", run) == 2


def test_run_each_on_an_empty_share_does_nothing() -> None:
    """Vérifie ARCH-42 : une part vide n'exécute rien et ne compte aucun échec."""

    def run(job_id: str) -> SequenceReport:  # pragma: no cover - ne doit pas être appelé
        raise AssertionError("run_each should not call anything on an empty share")

    assert run_each([], "analysis", run) == 0


def test_run_each_counts_a_document_left_failed() -> None:
    """Vérifie STEP-07, ARCH-07 : une étape qui enregistre son erreur et rend la main
    laisse le document `failed` sans lever ; la tâche Cloud Run doit tout de même
    sortir en non-zéro, sinon l'échec est invisible aux reprises de la plateforme."""
    assert run_each(["job-1"], "analysis", lambda _: _report(DocumentState.FAILED)) == 1


def test_run_each_counts_a_failed_step_of_a_targeted_rerun() -> None:
    """Vérifie STEP-07 : une réexécution ciblée ne change jamais `Book.state`, donc son
    échec n'apparaît que dans les `outcomes` — il doit quand même être compté."""
    failed = StepOutcome(step="P11", status=StepStatus.FAILED)

    count = run_each(["job-1"], "generation", lambda _: _report(DocumentState.COMPLETED, [failed]))

    assert count == 1
