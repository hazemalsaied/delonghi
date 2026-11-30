"""Tests du contrat d'étape et de l'orchestrateur (§5, STEP-01 à STEP-09, GEN-12)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

import pytest

from delonghi.core import paths
from delonghi.core.config import load_config
from delonghi.core.container import Ports, build_ports
from delonghi.core.errors import (
    DependencyNotSatisfiedError,
    InvalidPromptError,
    JobNotFoundError,
    PromptNotFoundError,
    TransientError,
    UnknownStepError,
)
from delonghi.core.models import (
    IngestionJob,
    JobMode,
    JobStep,
    LlmSchedule,
    ReviewGate,
    Sequence,
    StepStatus,
)
from delonghi.core.orchestrator import Orchestrator
from delonghi.core.prompts import PromptRegistry
from delonghi.core.retry import call_with_retry
from delonghi.core.steps import REGISTRY, Step, StepContext, StepResult
from tests.fakes import FakeClock, fake_registry

SLUG_A = "doc-a-0000000a"
SLUG_B = "doc-b-0000000b"


# --- étapes factices -------------------------------------------------------------------------


@dataclass
class CopyStep:
    """Lit l'artefact de chaque dépendance et écrit un artefact dérivé, de façon déterministe."""

    id: str
    name: str
    depends_on: tuple[str, ...] = ()
    fail_for: set[str] = field(default_factory=set)
    runs: int = 0

    def run(self, ctx: StepContext) -> StepResult:
        self.runs += 1
        if ctx.slug in self.fail_for:
            raise ValueError(f"boom in {self.id}")
        inputs = [
            ctx.storage.read(ctx.artifact_of(dep, "out.txt")).decode() for dep in self.depends_on
        ]
        content = f"{self.id}({','.join(inputs)})@{ctx.config.steps.chunk.max_tokens}"
        path = ctx.artifact("out.txt")
        ctx.storage.write(path, content.encode())
        return StepResult(artifacts=[path])


def _steps(**fail_for: set[str]) -> list[CopyStep]:
    return [
        CopyStep("P0", "ingest", fail_for=fail_for.get("P0", set())),
        CopyStep("P1", "preanalysis", ("P0",), fail_for=fail_for.get("P1", set())),
        CopyStep("P2", "cover", ("P1",)),
        CopyStep("P3", "metadata", ("P1",)),
    ]


def _job(
    job_id: str, slug: str, step_ids: tuple[str, ...] = ("P0", "P1", "P2", "P3")
) -> IngestionJob:
    return IngestionJob(
        id=job_id,
        slug=slug,
        version=1,
        user_id="u1",
        mode=JobMode.BATCH,
        llm_schedule=LlmSchedule.NOW,
        review_gate=ReviewGate.REQUIRED,
        status=StepStatus.PENDING,
        sequence=Sequence.A,
        steps=[JobStep(step=s) for s in step_ids],
        created_at=FakeClock().now(),
    )


def _setup(steps: list[CopyStep] | None = None, *jobs: IngestionJob) -> tuple[Orchestrator, Ports]:
    ports = build_ports(load_config(), fake_registry())
    for job in jobs or (_job("job-a", SLUG_A),):
        ports.state_store.save_job(job)
    orchestrator = Orchestrator(ports=ports, config=load_config(), steps=steps or _steps())
    return orchestrator, ports


def _status(ports: Ports, job_id: str, step: str) -> StepStatus:
    job = ports.state_store.get_job(job_id)
    assert job is not None
    return next(s for s in job.steps if s.step == step).status


# --- STEP-01 : contrat ------------------------------------------------------------------------


def test_fake_step_satisfies_step_protocol() -> None:
    """Vérifie STEP-01 : une étape expose identifiant, nom, dépendances et `run(ctx) -> StepResult`."""
    assert isinstance(CopyStep("P0", "ingest"), Step)
    assert isinstance(REGISTRY, dict)


def test_step_context_builds_paths_under_step_folder() -> None:
    """Vérifie STEP-02 : le contexte donne les chemins sous `runs/{slug}/v{n}/{NN}_{nom}/`."""
    ports = build_ports(load_config(), fake_registry())
    ctx = StepContext(
        slug=SLUG_A, version=2, step_id="P5", config=load_config(), ports=ports, prompts=None
    )

    assert ctx.artifact("pages.jsonl") == paths.step_file(SLUG_A, 2, "P5", "pages.jsonl")
    assert ctx.artifact_of("P1", "pages.json") == paths.step_file(SLUG_A, 2, "P1", "pages.json")
    assert ctx.storage is ports.storage
    assert ctx.clock is ports.clock


def test_registry_rejects_inconsistent_steps() -> None:
    """Vérifie STEP-01 : un identifiant en double ou une dépendance inconnue est refusé."""
    with pytest.raises(UnknownStepError):
        Orchestrator(
            ports=build_ports(load_config(), fake_registry()),
            config=load_config(),
            steps=[CopyStep("P1", "preanalysis", ("P0",))],
        )
    with pytest.raises(ValueError, match="duplicate"):
        Orchestrator(
            ports=build_ports(load_config(), fake_registry()),
            config=load_config(),
            steps=[CopyStep("P0", "ingest"), CopyStep("P0", "ingest")],
        )


# --- STEP-05 : statuts dans le StateStore ---------------------------------------------------


def test_successful_step_is_done_with_artifacts_and_times() -> None:
    """Vérifie STEP-05 : l'étape passe par `running` puis `done`, avec artefacts et horodatage."""
    orchestrator, ports = _setup()

    outcome = orchestrator.run_step("job-a", "P0")

    job = ports.state_store.get_job("job-a")
    assert job is not None
    step = job.steps[0]
    assert outcome.status is StepStatus.DONE
    assert step.status is StepStatus.DONE
    assert step.artifact_uris == [paths.step_file(SLUG_A, 1, "P0", "out.txt")]
    assert step.started_at == step.ended_at == ports.clock.now()
    assert step.error is None


def test_step_is_running_while_it_executes() -> None:
    """Vérifie STEP-05 : pendant son exécution, l'étape est enregistrée au statut `running`."""
    seen: list[StepStatus] = []

    @dataclass
    class Probe:
        id: str = "P0"
        name: str = "ingest"
        depends_on: tuple[str, ...] = ()

        def run(self, ctx: StepContext) -> StepResult:
            job = ctx.ports.state_store.get_job("job-a")
            assert job is not None
            seen.append(job.steps[0].status)
            return StepResult()

    orchestrator, _ = _setup([Probe()], _job("job-a", SLUG_A, ("P0",)))  # type: ignore[list-item]
    orchestrator.run_step("job-a", "P0")

    assert seen == [StepStatus.RUNNING]


def test_step_result_may_request_review() -> None:
    """Vérifie STEP-05 : une étape peut se terminer au statut `review`."""

    @dataclass
    class ReviewStep:
        id: str = "P0"
        name: str = "ingest"
        depends_on: tuple[str, ...] = ()

        def run(self, ctx: StepContext) -> StepResult:
            return StepResult(status=StepStatus.REVIEW)

    orchestrator, ports = _setup([ReviewStep()], _job("job-a", SLUG_A, ("P0",)))  # type: ignore[list-item]
    orchestrator.run_step("job-a", "P0")

    assert _status(ports, "job-a", "P0") is StepStatus.REVIEW


def test_unknown_job_or_step_is_reported() -> None:
    """Vérifie STEP-05 : un job ou une étape inconnus lèvent une erreur typée."""
    orchestrator, _ = _setup()

    with pytest.raises(JobNotFoundError):
        orchestrator.run_step("absent", "P0")
    with pytest.raises(UnknownStepError):
        orchestrator.run_step("job-a", "P9")


# --- STEP-06 : dépendances ---------------------------------------------------------------------


def test_step_refuses_to_run_with_unsatisfied_dependency() -> None:
    """Vérifie STEP-06 : une étape dont une dépendance n'est pas `done` ou `skipped` refuse de s'exécuter."""
    steps = _steps()
    orchestrator, ports = _setup(steps)

    with pytest.raises(DependencyNotSatisfiedError) as excinfo:
        orchestrator.run_step("job-a", "P1")

    assert excinfo.value.code == "DEPENDENCY_NOT_SATISFIED"
    assert "P0" in str(excinfo.value)
    assert steps[1].runs == 0
    assert _status(ports, "job-a", "P1") is StepStatus.PENDING


def test_skipped_dependency_is_accepted() -> None:
    """Vérifie STEP-06 : une dépendance `skipped` ne bloque pas l'étape."""
    job = _job("job-a", SLUG_A)
    job.steps[0] = JobStep(step="P0", status=StepStatus.SKIPPED)
    _, ports = _setup(_steps(), job)

    @dataclass
    class Independent:
        id: str = "P1"
        name: str = "preanalysis"
        depends_on: tuple[str, ...] = ("P0",)

        def run(self, ctx: StepContext) -> StepResult:
            return StepResult()

    orchestrator = Orchestrator(
        ports=ports,
        config=load_config(),
        steps=[_steps()[0], Independent()],  # type: ignore[list-item]
    )
    orchestrator.run_step("job-a", "P1")

    assert _status(ports, "job-a", "P1") is StepStatus.DONE


# --- STEP-07 : erreurs -------------------------------------------------------------------------


def test_exception_marks_step_failed_with_code_message_and_trace() -> None:
    """Vérifie STEP-07 : une exception passe l'étape à `failed` avec code, message et trace."""
    orchestrator, ports = _setup(_steps(P0={SLUG_A}))

    outcome = orchestrator.run_step("job-a", "P0")

    job = ports.state_store.get_job("job-a")
    assert job is not None
    error = job.steps[0].error
    assert outcome.status is StepStatus.FAILED
    assert job.steps[0].status is StepStatus.FAILED
    assert error is not None
    assert error.code == "UNEXPECTED_ERROR"
    assert error.message == "boom in P0"
    assert error.trace is not None and "ValueError" in error.trace


def test_business_error_code_is_kept() -> None:
    """Vérifie STEP-07 : le code d'une erreur métier typée est conservé."""

    @dataclass
    class Quota:
        id: str = "P0"
        name: str = "ingest"
        depends_on: tuple[str, ...] = ()

        def run(self, ctx: StepContext) -> StepResult:
            raise TransientError("quota", code="QUOTA_EXCEEDED")

    orchestrator, ports = _setup([Quota()], _job("job-a", SLUG_A, ("P0",)))  # type: ignore[list-item]
    orchestrator.run_step("job-a", "P0")

    job = ports.state_store.get_job("job-a")
    assert job is not None and job.steps[0].error is not None
    assert job.steps[0].error.code == "QUOTA_EXCEEDED"


def test_failure_does_not_interrupt_other_documents_of_a_batch() -> None:
    """Vérifie STEP-07 : l'échec d'un document n'interrompt pas les autres documents du batch."""
    steps = _steps(P1={SLUG_A})
    orchestrator, ports = _setup(steps, _job("job-a", SLUG_A), _job("job-b", SLUG_B))

    outcomes = orchestrator.run_batch(["job-a", "job-b"], ["P0", "P1", "P2", "P3"])

    assert [o.status for o in outcomes["job-a"]] == [StepStatus.DONE, StepStatus.FAILED]
    assert [o.status for o in outcomes["job-b"]] == [StepStatus.DONE] * 4
    assert _status(ports, "job-a", "P2") is StepStatus.PENDING
    assert _status(ports, "job-b", "P3") is StepStatus.DONE


def test_batch_keeps_completed_steps_when_a_dependency_blocks() -> None:
    """Vérifie STEP-06, STEP-07 : dans un batch, une dépendance non satisfaite est signalée sur la bonne étape."""
    job = _job("job-a", SLUG_A)
    job.steps[0] = JobStep(step="P0", status=StepStatus.FAILED)
    orchestrator, _ = _setup(_steps(), job, _job("job-b", SLUG_B))

    outcomes = orchestrator.run_batch(["job-a", "job-b"], ["P1", "P2"])

    [blocked] = outcomes["job-a"]
    assert (blocked.step, blocked.status) == ("P1", StepStatus.FAILED)
    assert blocked.error is not None and blocked.error.code == "DEPENDENCY_NOT_SATISFIED"
    assert [o.status for o in outcomes["job-b"]] == [StepStatus.FAILED]


def test_batch_survives_unexpected_store_failure() -> None:
    """Vérifie STEP-07 : une panne inattendue sur un document n'arrête pas le batch."""
    orchestrator, ports = _setup(_steps(), _job("job-a", SLUG_A), _job("job-b", SLUG_B))
    original = ports.state_store.get_job

    def flaky_get(job_id: str) -> IngestionJob | None:
        if job_id == "job-a":
            raise RuntimeError("store unavailable")
        return original(job_id)

    ports.state_store.get_job = flaky_get  # type: ignore[method-assign]
    outcomes = orchestrator.run_batch(["job-a", "job-b"], ["P0"])

    assert outcomes["job-a"][0].error is not None
    assert outcomes["job-a"][0].error.code == "UNEXPECTED_ERROR"
    assert outcomes["job-b"][0].status is StepStatus.DONE


def test_batch_reports_missing_job_and_continues() -> None:
    """Vérifie STEP-07 : un job introuvable est signalé sans bloquer les autres."""
    orchestrator, ports = _setup(_steps(), _job("job-b", SLUG_B))

    outcomes = orchestrator.run_batch(["absent", "job-b"], ["P0"])

    assert outcomes["absent"][0].status is StepStatus.FAILED
    assert outcomes["absent"][0].error is not None
    assert outcomes["absent"][0].error.code == "JOB_NOT_FOUND"
    assert _status(ports, "job-b", "P0") is StepStatus.DONE


# --- STEP-08 : nouvelles tentatives -----------------------------------------------------------


def test_transient_error_is_retried_with_exponential_backoff() -> None:
    """Vérifie STEP-08 : une erreur réseau est réessayée 3 fois avec attente exponentielle (FakeClock)."""
    clock = FakeClock()
    start = clock.now()
    attempts: list[int] = []

    def flaky() -> str:
        attempts.append(1)
        if len(attempts) < 3:
            raise ConnectionError("network down")
        return "ok"

    retries = load_config().retries
    assert call_with_retry(flaky, retries=retries, clock=clock) == "ok"
    assert len(attempts) == 3
    assert clock.sleeps == [2, 8]
    assert retries.max_attempts == 4
    assert clock.now() - start == timedelta(seconds=10)


def test_retries_are_exhausted_then_error_is_raised() -> None:
    """Vérifie STEP-08 : après l'appel initial et 3 reprises (2 s, 8 s, 30 s), l'erreur remonte."""
    clock = FakeClock()
    calls: list[int] = []

    def always_down() -> None:
        calls.append(1)
        raise TransientError("503 from provider")

    with pytest.raises(TransientError):
        call_with_retry(always_down, retries=load_config().retries, clock=clock)
    assert len(calls) == 4
    assert clock.sleeps == [2, 8, 30]


def test_non_transient_error_is_not_retried() -> None:
    """Vérifie STEP-08 : une erreur non réseau (sortie invalide, bug) n'est pas réessayée."""
    clock = FakeClock()
    calls: list[int] = []

    def broken() -> None:
        calls.append(1)
        raise ValueError("bad input")

    with pytest.raises(ValueError):
        call_with_retry(broken, retries=load_config().retries, clock=clock)
    assert calls == [1]
    assert clock.sleeps == []


def test_backoff_reuses_last_delay_when_attempts_exceed_list() -> None:
    """Vérifie STEP-08 : avec plus de tentatives que de délais configurés, le dernier délai est réutilisé."""
    clock = FakeClock()
    retries = load_config({"retries": {"max_attempts": 5, "backoff_seconds": [1, 4]}}).retries

    with pytest.raises(TimeoutError):
        call_with_retry(lambda: (_ for _ in ()).throw(TimeoutError()), retries=retries, clock=clock)
    assert clock.sleeps == [1, 4, 4, 4]


# --- STEP-09 : invalidation ------------------------------------------------------------------


def test_rerunning_a_step_invalidates_its_dependents() -> None:
    """Vérifie STEP-09 : relancer une étape passe ses dépendantes (directes et indirectes) à `pending`."""
    orchestrator, ports = _setup()
    orchestrator.run_steps("job-a", ["P0", "P1", "P2", "P3"])
    assert _status(ports, "job-a", "P3") is StepStatus.DONE

    orchestrator.run_step("job-a", "P0")

    assert _status(ports, "job-a", "P0") is StepStatus.DONE
    for step in ("P1", "P2", "P3"):
        assert _status(ports, "job-a", step) is StepStatus.PENDING


def test_rerun_keeps_skipped_dependents() -> None:
    """Vérifie STEP-09 : une dépendante désactivée (`skipped`) n'est pas remise à `pending`."""
    orchestrator, ports = _setup()
    orchestrator.run_steps("job-a", ["P0", "P1"])
    job = ports.state_store.get_job("job-a")
    assert job is not None
    job.steps[2] = JobStep(step="P2", status=StepStatus.SKIPPED)
    ports.state_store.save_job(job)

    orchestrator.run_step("job-a", "P0")

    assert _status(ports, "job-a", "P1") is StepStatus.PENDING
    assert _status(ports, "job-a", "P2") is StepStatus.SKIPPED


def test_first_run_does_not_touch_other_steps() -> None:
    """Vérifie STEP-09 : la première exécution d'une étape n'invalide rien."""
    job = _job("job-a", SLUG_A)
    job.steps[2] = JobStep(step="P2", status=StepStatus.SKIPPED)
    orchestrator, ports = _setup(_steps(), job)

    orchestrator.run_step("job-a", "P0")

    assert _status(ports, "job-a", "P2") is StepStatus.SKIPPED


# --- STEP-03 et GEN-12 -------------------------------------------------------------------------


def test_step_is_idempotent() -> None:
    """Vérifie STEP-03 : deux exécutions avec les mêmes entrées produisent le même artefact."""
    orchestrator, ports = _setup()
    orchestrator.run_steps("job-a", ["P0", "P1"])
    path = paths.step_file(SLUG_A, 1, "P1", "out.txt")
    first = ports.storage.read(path)

    orchestrator.run_steps("job-a", ["P0", "P1"])

    assert ports.storage.read(path) == first == b"P1(P0()@512)@512"


def test_single_step_runs_from_existing_artifacts() -> None:
    """Vérifie GEN-12 : une étape s'exécute seule à partir des artefacts des étapes précédentes."""
    job = _job("job-a", SLUG_A)
    job.steps[1] = JobStep(step="P1", status=StepStatus.DONE)
    steps = _steps()
    orchestrator, ports = _setup(steps, job)
    ports.storage.write(paths.step_file(SLUG_A, 1, "P1", "out.txt"), b"from-previous-run")

    orchestrator.run_step("job-a", "P3")

    assert (
        ports.storage.read(paths.step_file(SLUG_A, 1, "P3", "out.txt"))
        == b"P3(from-previous-run)@512"
    )
    assert [s.runs for s in steps] == [0, 0, 0, 1]


def test_run_steps_stops_at_first_failure() -> None:
    """Vérifie STEP-07 : dans un document, la séquence s'arrête à la première étape en échec."""
    steps = _steps(P1={SLUG_A})
    orchestrator, _ = _setup(steps)

    outcomes = orchestrator.run_steps("job-a", ["P0", "P1", "P2"])

    assert [o.step for o in outcomes] == ["P0", "P1"]
    assert steps[2].runs == 0


# --- STEP-04 : prompts -------------------------------------------------------------------------


def test_prompt_registry_loads_by_name_and_version() -> None:
    """Vérifie STEP-04 : un prompt versionné se charge par nom et version depuis `prompts/`."""
    registry = PromptRegistry.from_repository()
    prompt = registry.get("p9_summarize_map", 1)

    assert (prompt.name, prompt.version, prompt.step, prompt.model_role) == (
        "p9_summarize_map",
        1,
        "P9",
        "strong",
    )
    assert prompt.version_label == "v1"
    assert "unit_text" in prompt.variables
    assert prompt.system.strip()
    assert "{{ unit_text }}" in prompt.user
    assert prompt.output_schema == "delonghi.core.models.summaries.SummaryText"


def test_prompt_registry_rejects_unknown_prompt() -> None:
    """Vérifie STEP-04 : un prompt inexistant (nom ou version) est refusé avec une erreur typée."""
    registry = PromptRegistry.from_repository()

    with pytest.raises(PromptNotFoundError) as unknown_name:
        registry.get("p99_nothing", 1)
    with pytest.raises(PromptNotFoundError):
        registry.get("p9_summarize_map", 42)

    assert unknown_name.value.code == "PROMPT_NOT_FOUND"


def test_every_repository_prompt_is_valid() -> None:
    """Vérifie STEP-04 : tous les prompts du dépôt ont un en-tête cohérent avec leur nom de fichier."""
    registry = PromptRegistry.from_repository()

    assert len(registry.names()) >= 11
    for name in registry.names():
        prompt = registry.latest(name)
        assert prompt.name == name
        assert prompt.user.strip(), name


def test_malformed_prompt_is_rejected(tmp_path: Path) -> None:
    """Vérifie STEP-04 : un prompt dont l'en-tête ne correspond pas au nom de fichier est refusé."""
    root = tmp_path
    (root / "p1_x.v1.md").write_text(
        "---\nname: p1_other\nversion: 1\nstep: P1\nmodel_role: light\nvariables: []\n---\n## System\ns\n## User\nu\n",
        encoding="utf-8",
    )
    (root / "p1_y.v1.md").write_text("no front matter", encoding="utf-8")

    registry = PromptRegistry(root)
    with pytest.raises(InvalidPromptError, match="header says") as mismatch:
        registry.get("p1_x", 1)
    with pytest.raises(InvalidPromptError, match="missing YAML header"):
        registry.get("p1_y", 1)

    assert mismatch.value.code == "INVALID_PROMPT"


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        ("---\nname: p1_z\nversion: 1\n", "unterminated"),
        ("---\nname: [unclosed\n---\n## User\nu\n", "invalid header"),
        ("---\nname: p1_z\nversion: 1\nstep: P1\nmodel_role: light\n---\n## System\ns\n", "User"),
    ],
)
def test_prompt_structure_errors(tmp_path: Path, content: str, reason: str) -> None:
    """Vérifie STEP-04 : en-tête non fermé, YAML invalide ou section `## User` absente sont refusés."""
    (tmp_path / "p1_z.v1.md").write_text(content, encoding="utf-8")

    with pytest.raises(InvalidPromptError, match=reason):
        PromptRegistry(tmp_path).get("p1_z", 1)


def test_latest_prompt_version_and_unknown_name(tmp_path: Path) -> None:
    """Vérifie STEP-04 : `latest` choisit la version la plus haute et refuse un nom inconnu."""
    for version in (1, 2):
        (tmp_path / f"p1_z.v{version}.md").write_text(
            f"---\nname: p1_z\nversion: {version}\nstep: P1\nmodel_role: light\n---\n## User\nu{version}\n",
            encoding="utf-8",
        )
    (tmp_path / "README.md").write_text("ignored", encoding="utf-8")
    registry = PromptRegistry(tmp_path)

    assert registry.latest("p1_z").user == "u2"
    assert registry.names() == ["p1_z"]
    with pytest.raises(PromptNotFoundError):
        registry.latest("absent")


def test_no_backoff_configured_means_no_wait() -> None:
    """Vérifie STEP-08 : sans délai configuré, les tentatives s'enchaînent sans attente."""
    clock = FakeClock()
    retries = load_config({"retries": {"max_attempts": 2, "backoff_seconds": []}}).retries

    with pytest.raises(ConnectionError):
        call_with_retry(
            lambda: (_ for _ in ()).throw(ConnectionError()), retries=retries, clock=clock
        )
    assert clock.sleeps == [0.0]


def test_step_missing_from_job_is_reported() -> None:
    """Vérifie STEP-05 : une étape connue mais absente du job lève une erreur typée."""
    orchestrator, _ = _setup(_steps(), _job("job-a", SLUG_A, ("P0",)))

    orchestrator.run_step("job-a", "P0")

    with pytest.raises(UnknownStepError, match="not part of job"):
        orchestrator.run_step("job-a", "P1")


def test_rerun_ignores_dependents_absent_from_job() -> None:
    """Vérifie STEP-09 : l'invalidation ne touche que les étapes présentes dans le job."""
    orchestrator, ports = _setup(_steps(), _job("job-a", SLUG_A, ("P0", "P1")))
    orchestrator.run_steps("job-a", ["P0", "P1"])

    orchestrator.run_step("job-a", "P0")

    job = ports.state_store.get_job("job-a")
    assert job is not None
    assert [(s.step, s.status) for s in job.steps] == [
        ("P0", StepStatus.DONE),
        ("P1", StepStatus.PENDING),
    ]


def test_prompt_renders_with_jinja2() -> None:
    """Vérifie STEP-04, STEP-03 : un prompt du dépôt se rend avec ses variables (Jinja2, boucles comprises), de façon déterministe."""
    prompt = PromptRegistry.from_repository().get("p3_metadata", 1)
    variables = {
        "main_language": "fra",
        "page_count": 96,
        "pages_text": [{"page_index": 3, "text": "Antoine de Saint-Exupéry"}],
    }
    variables = {name: variables.get(name, "x") for name in prompt.variables}

    first = prompt.render(**variables)

    assert first == prompt.render(**variables)
    assert (first.name, first.version) == ("p3_metadata", "v1")
    assert "{{" not in first.user and "{%" not in first.user
    assert first.system


def test_prompt_render_rejects_missing_or_undeclared_variables(tmp_path: Path) -> None:
    """Vérifie STEP-04 : une variable manquante, non déclarée ou indéfinie dans le gabarit est une erreur."""
    from delonghi.core.errors import PromptRenderError

    (tmp_path / "p1_t.v1.md").write_text(
        "---\nname: p1_t\nversion: 1\nstep: P1\nmodel_role: light\nvariables: [title]\n---\n"
        "## System\nBe brief.\n## User\n{% for a in authors %}{{ a }}{% endfor %} {{ title }}\n",
        encoding="utf-8",
    )
    prompt = PromptRegistry(tmp_path).get("p1_t", 1)

    with pytest.raises(PromptRenderError, match="missing"):
        prompt.render()
    with pytest.raises(PromptRenderError, match="undeclared"):
        prompt.render(title="T", other=1)
    with pytest.raises(PromptRenderError, match="authors"):
        prompt.render(title="T")
