"""Tests des séquences A et B, des états du document et de la revue (§5.3, SEQ)."""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

import pytest

from delonghi.core import paths
from delonghi.core.artifacts import read_model, write_json
from delonghi.core.config import PipelineConfig, load_config
from delonghi.core.container import Ports, build_ports
from delonghi.core.errors import (
    DependencyNotSatisfiedError,
    InvalidStateTransitionError,
    InvalidSummaryPlanError,
    ValidationRequiredError,
)
from delonghi.core.models import (
    Book,
    BoundingBox,
    DocumentKind,
    DocumentState,
    IngestionJob,
    JobMode,
    JobStep,
    LlmSchedule,
    NodeKind,
    Provenance,
    ReviewGate,
    Sequence,
    StepStatus,
    SummaryPlan,
    SummaryPlanResult,
    SummaryStrategy,
    SummaryUnit,
    TocEntry,
    TocEntryStatus,
    UnitKind,
    VerifiedToc,
)
from delonghi.core.models.extraction import (
    BlockType,
    DoclingExtraction,
    ExtractedBlock,
    ExtractedPage,
)
from delonghi.core.models.structure import Node, StructureTree
from delonghi.core.orchestrator import Orchestrator
from delonghi.core.pricing import PricingGrid, load_pricing
from delonghi.core.review import (
    AnalysisFindings,
    findings_from_book,
    quality_alerts,
    stale_documents,
)
from delonghi.core.sequences import SEQUENCE_A, SEQUENCE_B, SequenceRunner
from delonghi.core.state_machine import TRANSITIONS, check_transition
from delonghi.core.steps import StepContext, StepResult
from tests.fakes import FakeClock, fake_registry

REPOSITORY_PRICING = Path(__file__).resolve().parents[2] / "config" / "pricing.yaml"

SLUG = "le-petit-prince-a71c0e94"
ALL_STEPS = SEQUENCE_A + SEQUENCE_B
DEPENDS_ON = {
    "P0": (),
    "P1": ("P0",),
    "P2": ("P1",),
    "P3": ("P1",),
    "P4": ("P1", "P3"),
    "P5": ("P0",),
    "P6": ("P4", "P5"),
    "P7": ("P5", "P6"),
    "P8": ("P5", "P7"),
    "P9": ("P8",),
    "P10": ("P6", "P9"),
    "P11": ("P6", "P9", "P10"),
    "P12": ("P7", "P8"),
    "P13": ("P2", "P3", "P7", "P9", "P10", "P11", "P12"),
}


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
class World:
    ports: Ports
    runner: SequenceRunner
    log: list[str]
    clock: FakeClock
    findings: AnalysisFindings = field(default_factory=AnalysisFindings)


def _toc(*statuses: TocEntryStatus | None) -> list[TocEntry]:
    return [
        TocEntry(id=f"t{i}", title=f"Chapitre {i}", level=1, source=Provenance.EXTRACTED, status=s)
        for i, s in enumerate(statuses, start=1)
    ]


def _world(
    *,
    config: PipelineConfig | None = None,
    llm_schedule: LlmSchedule = LlmSchedule.NOW,
    failing: str | None = None,
    book: Book | None = None,
    use_book_findings: bool = False,
    pricing_grid: PricingGrid | None = None,
) -> World:
    config = config or load_config()
    ports = build_ports(config, fake_registry(), pricing_grid=pricing_grid)
    clock = ports.clock
    assert isinstance(clock, FakeClock)
    log: list[str] = []
    steps = [Recorder(s, s.lower(), DEPENDS_ON[s], log, fail=(s == failing)) for s in ALL_STEPS]
    ports.state_store.save_book(
        book or Book(slug=SLUG, sha256="a" * 64, original_filename="x.pdf", owner_id="u1")
    )
    ports.state_store.save_job(
        IngestionJob(
            id="job-1",
            slug=SLUG,
            version=1,
            user_id="u1",
            mode=JobMode.ONESHOT,
            llm_schedule=llm_schedule,
            review_gate=config.review.review_gate,
            status=StepStatus.PENDING,
            sequence=Sequence.A,
            steps=[JobStep(step=s) for s in ALL_STEPS],
            created_at=clock.now(),
        )
    )
    orchestrator = Orchestrator(ports=ports, config=config, steps=steps)
    world = World(ports=ports, runner=None, log=log, clock=clock)  # type: ignore[arg-type]
    world.runner = SequenceRunner(
        orchestrator,
        findings=None if use_book_findings else (lambda job, book: world.findings),
    )
    return world


def _book(world: World) -> Book:
    book = world.ports.state_store.get_book(SLUG)
    assert book is not None
    return book


# --- SEQ-01, SEQ-02 -------------------------------------------------------------------------------


def test_sequences_split_the_pipeline() -> None:
    """Vérifie SEQ-01 : A couvre P0 à P8, B couvre P9 à P13."""
    assert tuple(f"P{i}" for i in range(9)) == SEQUENCE_A
    assert tuple(f"P{i}" for i in range(9, 14)) == SEQUENCE_B


def test_sequence_a_stops_after_p8_awaiting_validation() -> None:
    """Vérifie SEQ-01, SEQ-02 : la séquence A s'arrête après P8 et le document attend la validation."""
    world = _world()

    report = world.runner.run_analysis("job-1")

    assert world.log == list(SEQUENCE_A)
    assert report.state is DocumentState.AWAITING_VALIDATION
    assert _book(world).state is DocumentState.AWAITING_VALIDATION


def test_sequence_b_refuses_to_start_without_validation() -> None:
    """Vérifie SEQ-02 : la séquence B ne démarre pas sans validation humaine."""
    world = _world()
    world.runner.run_analysis("job-1")
    world.log.clear()

    with pytest.raises(ValidationRequiredError) as excinfo:
        world.runner.run_generation("job-1")

    assert excinfo.value.code == "VALIDATION_REQUIRED"
    assert world.log == []
    assert _book(world).state is DocumentState.AWAITING_VALIDATION


def test_failed_step_marks_document_failed() -> None:
    """Vérifie SEQ-01 : l'échec d'une étape de A passe le document à `failed` et arrête la séquence."""
    world = _world(failing="P5")

    report = world.runner.run_analysis("job-1")

    assert report.state is DocumentState.FAILED
    assert world.log == ["P0", "P1", "P2", "P3", "P4", "P5"]
    assert _book(world).state is DocumentState.FAILED


# --- SEQ-05, SEQ-07 -----------------------------------------------------------------------------


def test_validate_records_author_time_and_changes_then_runs_b() -> None:
    """Vérifie SEQ-05, SEQ-07 : la validation enregistre auteur, horodatage et modifications, puis lance B."""
    world = _world()
    world.runner.run_analysis("job-1")
    world.clock.advance(timedelta(hours=3))
    world.log.clear()

    report = world.runner.validate("job-1", by="u1", changed=["summary_plan"])

    validation = _book(world).validation
    assert validation.validated_by == "u1"
    assert validation.validated_at == world.clock.now()
    assert validation.changed == ["summary_plan"]
    assert world.log == list(SEQUENCE_B)
    assert report.state is DocumentState.COMPLETED


def test_validation_with_off_peak_schedule_plans_b() -> None:
    """Vérifie SEQ-07 et SCH-03 : en mode `off_peak`, pendant les heures pleines
    DeepSeek, la validation planifie B (`scheduled`) au lieu de l'exécuter."""
    world = _world(llm_schedule=LlmSchedule.OFF_PEAK, pricing_grid=load_pricing(REPOSITORY_PRICING))
    world.runner.run_analysis("job-1")
    world.log.clear()
    world.clock.advance(timedelta(hours=14))  # Monday noon -> Tuesday 02:00 UTC (peak)

    report = world.runner.validate("job-1", by="u1")

    assert report.state is DocumentState.GENERATION_SCHEDULED
    assert world.log == []
    world.runner.run_generation("job-1")
    assert _book(world).state is DocumentState.COMPLETED
    assert world.log == list(SEQUENCE_B)


def test_off_peak_schedule_without_a_pricing_grid_generates_immediately() -> None:
    """Vérifie SCH-03 : sans grille tarifaire chargée (`ports.pricing_grid is None`),
    un job `off_peak` génère tout de même immédiatement (pas de report possible)."""
    world = _world(llm_schedule=LlmSchedule.OFF_PEAK, pricing_grid=None)
    world.runner.run_analysis("job-1")
    world.log.clear()
    world.clock.advance(timedelta(hours=14))  # would be peak, if a grid were loaded

    report = world.runner.validate("job-1", by="u1")

    assert report.state is DocumentState.COMPLETED
    assert world.log == list(SEQUENCE_B)


def test_off_peak_schedule_outside_peak_hours_generates_immediately() -> None:
    """Vérifie SCH-03 : une grille est chargée, mais l'heure courante est déjà hors
    heures pleines DeepSeek : la séquence B s'exécute tout de suite."""
    world = _world(llm_schedule=LlmSchedule.OFF_PEAK, pricing_grid=load_pricing(REPOSITORY_PRICING))
    world.runner.run_analysis("job-1")
    world.log.clear()
    # DEFAULT_NOW (Monday 12:00 UTC) is already off-peak; no `advance` needed.

    report = world.runner.validate("job-1", by="u1")

    assert report.state is DocumentState.COMPLETED
    assert world.log == list(SEQUENCE_B)


def test_now_schedule_generates_immediately_even_during_peak_hours() -> None:
    """Vérifie SCH-07 : un job `now` s'exécute toujours immédiatement, même en
    heures pleines DeepSeek (contrairement à `off_peak`, SCH-03)."""
    world = _world(llm_schedule=LlmSchedule.NOW, pricing_grid=load_pricing(REPOSITORY_PRICING))
    world.runner.run_analysis("job-1")
    world.log.clear()
    world.clock.advance(timedelta(hours=14))  # Monday noon -> Tuesday 02:00 UTC (peak)

    report = world.runner.validate("job-1", by="u1")

    assert report.state is DocumentState.COMPLETED
    assert world.log == list(SEQUENCE_B)


def test_off_peak_schedule_during_peak_only_defers_billed_steps() -> None:
    """Vérifie SCH-03, SCH-04 : seules les étapes de B qui appellent un modèle
    facturé par fenêtre passent à `scheduled` ; les autres (ex. P12, P13) restent
    `pending`, non retardées."""
    from delonghi.core.scheduling import resume_time, steps_to_defer

    grid = load_pricing(REPOSITORY_PRICING)
    world = _world(llm_schedule=LlmSchedule.OFF_PEAK, pricing_grid=grid)
    world.runner.run_analysis("job-1")
    world.clock.advance(timedelta(hours=14))  # Monday noon -> Tuesday 02:00 UTC (peak)
    expected_resume_at = resume_time(grid, world.clock.now())
    assert expected_resume_at is not None

    world.runner.validate("job-1", by="u1")

    job = world.ports.state_store.get_job("job-1")
    assert job is not None
    by_id = {s.step: s for s in job.steps}
    billed = set(steps_to_defer(SEQUENCE_B))
    for step_id in SEQUENCE_B:
        if step_id in billed:
            assert by_id[step_id].status is StepStatus.SCHEDULED
            assert by_id[step_id].scheduled_for == expected_resume_at
        else:
            assert by_id[step_id].status is StepStatus.PENDING
            assert by_id[step_id].scheduled_for is None


def test_validate_requires_awaiting_validation_state() -> None:
    """Vérifie SEQ-05 : on ne valide qu'un document en attente de validation."""
    world = _world()

    with pytest.raises(InvalidStateTransitionError):
        world.runner.validate("job-1", by="u1")


# --- SEQ-06 -------------------------------------------------------------------------------------


def test_toc_edit_during_review_reruns_p7_p8_and_waits_again() -> None:
    """Vérifie SEQ-06, P6-09 : une modification de la TDM relance P7 et P8, remet en
    `awaiting_validation`, et porte la provenance `manual`."""
    world = _world()
    world.runner.run_analysis("job-1")
    world.log.clear()
    edited = _toc(TocEntryStatus.VERIFIED, TocEntryStatus.VERIFIED)

    report = world.runner.revise_toc("job-1", edited)

    assert world.log == ["P7", "P8"]
    assert report.state is DocumentState.AWAITING_VALIDATION
    book = _book(world)
    assert [e.title for e in book.toc] == ["Chapitre 1", "Chapitre 2"]
    assert {e.source for e in book.toc} == {Provenance.MANUAL}
    assert "toc" in book.validation.changed
    stored = read_model(
        world.ports.storage, paths.step_file(SLUG, 1, "P6", "verified.json"), VerifiedToc
    )
    assert stored.schema_version
    assert [entry.title for entry in stored.entries] == ["Chapitre 1", "Chapitre 2"]

    world.runner.validate("job-1", by="u1", changed=["summary_plan"])
    assert _book(world).validation.changed == ["toc", "summary_plan"]


def test_toc_edit_outside_review_is_refused() -> None:
    """Vérifie SEQ-06 : la TDM ne se modifie par cette voie que pendant la revue."""
    world = _world()

    with pytest.raises(InvalidStateTransitionError):
        world.runner.revise_toc("job-1", _toc(TocEntryStatus.VERIFIED))


# --- SEQ-08, SEQ-09 -----------------------------------------------------------------------------


def test_auto_gate_without_alert_starts_b() -> None:
    """Vérifie SEQ-08 : avec `review_gate: auto` et sans alerte, B démarre automatiquement."""
    world = _world(config=load_config({"review": {"review_gate": "auto"}}))

    report = world.runner.run_analysis("job-1")

    assert world.log == list(ALL_STEPS)
    assert report.state is DocumentState.COMPLETED
    assert _book(world).validation.validated_by is None


def test_auto_gate_with_alert_requires_review() -> None:
    """Vérifie SEQ-08, SEQ-09 : avec `auto` et une alerte de qualité, la revue reste obligatoire."""
    world = _world(config=load_config({"review": {"review_gate": "auto"}}))
    world.findings = AnalysisFindings(plan_corrected=True)

    report = world.runner.run_analysis("job-1")

    assert world.log == list(SEQUENCE_A)
    assert report.state is DocumentState.AWAITING_VALIDATION
    assert [a.code for a in _book(world).validation.alerts] == ["PLAN_CORRECTED"]


def test_required_gate_stores_alerts_for_review() -> None:
    """Vérifie SEQ-02, SEQ-09 : les alertes sont conservées pour la revue."""
    world = _world()
    world.findings = AnalysisFindings(verified_ratio=0.5)

    world.runner.run_analysis("job-1")

    assert [a.code for a in _book(world).validation.alerts] == ["LOW_VERIFIED_RATIO"]


def test_alert_low_verified_ratio() -> None:
    """Vérifie SEQ-09, P6-08 : proportion d'entrées `verified` ou `shifted` inférieure à `min_verified_ratio`."""
    assert [a.code for a in quality_alerts(AnalysisFindings(verified_ratio=0.79), 0.8)] == [
        "LOW_VERIFIED_RATIO"
    ]
    assert quality_alerts(AnalysisFindings(verified_ratio=0.8), 0.8) == []


def test_alert_empty_toc_for_book_only() -> None:
    """Vérifie SEQ-09 : TDM vide (`TOC_NOT_FOUND`) pour un document qui n'est pas un article."""
    assert [a.code for a in quality_alerts(AnalysisFindings(toc_empty=True), 0.8)] == [
        "TOC_NOT_FOUND"
    ]
    assert quality_alerts(AnalysisFindings(toc_empty=True, is_article=True), 0.8) == []


def test_alert_plan_corrected() -> None:
    """Vérifie SEQ-09 : P8 a dû corriger le plan pour violation d'invariant."""
    assert [a.code for a in quality_alerts(AnalysisFindings(plan_corrected=True), 0.8)] == [
        "PLAN_CORRECTED"
    ]


def test_findings_from_book() -> None:
    """Vérifie SEQ-09 : la proportion vérifiée et la TDM vide se déduisent du document."""
    book = Book(
        slug=SLUG,
        sha256="a" * 64,
        original_filename="x.pdf",
        owner_id="u1",
        toc=_toc(
            TocEntryStatus.VERIFIED,
            TocEntryStatus.SHIFTED,
            TocEntryStatus.FUZZY,
            TocEntryStatus.MISSING,
        ),
    )
    findings = findings_from_book(book)
    assert findings == AnalysisFindings(verified_ratio=0.5, toc_empty=False, is_article=False)

    empty = findings_from_book(
        book.model_copy(update={"toc": [], "document_kind": DocumentKind.ARTICLE})
    )
    assert empty == AnalysisFindings(verified_ratio=None, toc_empty=True, is_article=True)


def test_default_findings_come_from_the_book() -> None:
    """Vérifie SEQ-09 : sans fournisseur dédié, les alertes sont calculées à partir du document."""
    book = Book(slug=SLUG, sha256="a" * 64, original_filename="x.pdf", owner_id="u1")
    world = _world(
        config=load_config({"review": {"review_gate": "auto"}}), book=book, use_book_findings=True
    )

    world.runner.run_analysis("job-1")

    assert [a.code for a in _book(world).validation.alerts] == ["TOC_NOT_FOUND"]
    assert _book(world).state is DocumentState.AWAITING_VALIDATION


# --- SEQ-11 -------------------------------------------------------------------------------------


def test_stale_documents_are_reported() -> None:
    """Vérifie SEQ-11 : un document en attente depuis plus de `stale_after_days` est signalé."""
    world = _world()
    world.runner.run_analysis("job-1")
    store = world.ports.state_store

    world.clock.advance(timedelta(days=30))
    assert stale_documents(store, now=world.clock.now(), stale_after_days=30) == []

    world.clock.advance(timedelta(seconds=1))
    assert [b.slug for b in stale_documents(store, now=world.clock.now(), stale_after_days=30)] == [
        SLUG
    ]


# --- machine à états ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("source", "target"),
    [
        (DocumentState.ANALYSIS_PENDING, DocumentState.COMPLETED),
        (DocumentState.ANALYSIS_PENDING, DocumentState.GENERATION_RUNNING),
        (DocumentState.AWAITING_VALIDATION, DocumentState.COMPLETED),
        (DocumentState.GENERATION_RUNNING, DocumentState.AWAITING_VALIDATION),
        (DocumentState.COMPLETED, DocumentState.GENERATION_RUNNING),
    ],
)
def test_invalid_transitions_are_refused(source: DocumentState, target: DocumentState) -> None:
    """Vérifie SEQ-12 : les transitions hors du tableau du §5.3 sont refusées."""
    with pytest.raises(InvalidStateTransitionError) as excinfo:
        check_transition(source, target)
    assert excinfo.value.code == "INVALID_STATE_TRANSITION"


def test_transition_table_covers_every_state() -> None:
    """Vérifie SEQ-12 : chaque état du §5.3 figure dans le tableau des transitions."""
    assert set(TRANSITIONS) == set(DocumentState)
    for targets in TRANSITIONS.values():
        assert targets <= set(DocumentState)


def test_valid_path_through_both_sequences() -> None:
    """Vérifie SEQ-01, SEQ-02, SEQ-12 : le parcours nominal est autorisé."""
    path = [
        DocumentState.ANALYSIS_PENDING,
        DocumentState.ANALYSIS_RUNNING,
        DocumentState.AWAITING_VALIDATION,
        DocumentState.GENERATION_SCHEDULED,
        DocumentState.GENERATION_RUNNING,
        DocumentState.COMPLETED,
    ]
    for source, target in itertools.pairwise(path):
        check_transition(source, target)


def test_review_gate_value_is_read_from_job() -> None:
    """Vérifie SEQ-08 : le contrôle de validation est celui enregistré dans le job, pas la configuration courante."""
    world = _world(config=load_config({"review": {"review_gate": "auto"}}))
    job = world.ports.state_store.get_job("job-1")
    assert job is not None
    world.ports.state_store.save_job(job.model_copy(update={"review_gate": ReviewGate.REQUIRED}))

    report = world.runner.run_analysis("job-1")

    assert report.state is DocumentState.AWAITING_VALIDATION
    assert world.log == list(SEQUENCE_A)


def test_failure_during_toc_revision_marks_document_failed() -> None:
    """Vérifie SEQ-06 : si P7 échoue après une modification de la TDM, le document passe à `failed`."""
    world = _world()
    world.runner.run_analysis("job-1")
    p7 = world.runner.orchestrator.steps["P7"]
    assert isinstance(p7, Recorder)
    p7.fail = True

    report = world.runner.revise_toc("job-1", _toc(TocEntryStatus.VERIFIED))

    assert report.state is DocumentState.FAILED
    assert _book(world).state is DocumentState.FAILED


def test_failure_in_sequence_b_marks_document_failed() -> None:
    """Vérifie SEQ-01 : l'échec d'une étape de B passe le document à `failed`."""
    world = _world(failing="P11")
    world.runner.run_analysis("job-1")

    report = world.runner.validate("job-1", by="u1")

    assert report.state is DocumentState.FAILED
    assert world.log[-1] == "P11"


def test_job_without_document_is_reported() -> None:
    """Vérifie SEQ-01 : un job dont le document est introuvable est refusé."""
    world = _world()
    job = world.ports.state_store.get_job("job-1")
    assert job is not None
    world.ports.state_store.save_job(
        job.model_copy(update={"id": "job-2", "slug": "absent-doc-00000000"})
    )

    with pytest.raises(InvalidStateTransitionError, match="no document"):
        world.runner.run_analysis("job-2")


def test_generation_refused_after_failed_analysis() -> None:
    """Vérifie SEQ-02 : un document en échec pendant A ne peut pas lancer B sans validation."""
    world = _world(failing="P3")
    world.runner.run_analysis("job-1")
    world.log.clear()

    with pytest.raises(ValidationRequiredError):
        world.runner.run_generation("job-1")
    assert world.log == []


def test_failed_generation_can_be_relaunched() -> None:
    """Vérifie SEQ-02 : une séquence B en échec, déjà validée, peut être relancée."""
    world = _world(failing="P11")
    world.runner.run_analysis("job-1")
    world.runner.validate("job-1", by="u1")
    p11 = world.runner.orchestrator.steps["P11"]
    assert isinstance(p11, Recorder)
    p11.fail = False
    world.log.clear()

    report = world.runner.run_generation("job-1")

    assert report.state is DocumentState.COMPLETED
    assert world.log == list(SEQUENCE_B)


def test_revised_entries_become_manual() -> None:
    """Vérifie SEQ-06, GEN-14 : les entrées modifiées pendant la revue portent la provenance `manual`."""
    original = _toc(TocEntryStatus.VERIFIED, TocEntryStatus.FUZZY)
    book = Book(slug=SLUG, sha256="a" * 64, original_filename="x.pdf", owner_id="u1", toc=original)
    world = _world(book=book)
    world.runner.run_analysis("job-1")
    edited = [
        original[0],
        original[1].model_copy(update={"title": "Chapitre corrigé", "pdf_page": 12}),
    ]

    world.runner.revise_toc("job-1", edited)

    sources = [entry.source for entry in _book(world).toc]
    assert sources == [Provenance.EXTRACTED, Provenance.MANUAL]


def test_step_that_cannot_start_fails_the_document() -> None:
    """Vérifie SEQ-01, STEP-07 : une erreur empêchant une étape de démarrer passe le document à `failed`."""
    world = _world()
    job = world.ports.state_store.get_job("job-1")
    assert job is not None
    job.steps = [s for s in job.steps if s.step != "P5"]
    world.ports.state_store.save_job(job)

    with pytest.raises(DependencyNotSatisfiedError):
        world.runner.run_analysis("job-1")
    assert _book(world).state is DocumentState.FAILED


def test_article_skips_p4_and_p6() -> None:
    """Vérifie SEQ-01 : les étapes `skipped` du job (P4 et P6 pour un article, §5.2) ne sont pas exécutées."""
    world = _world()
    job = world.ports.state_store.get_job("job-1")
    assert job is not None
    job.steps = [
        JobStep(step=s.step, status=StepStatus.SKIPPED) if s.step in {"P4", "P6"} else s
        for s in job.steps
    ]
    world.ports.state_store.save_job(job)

    report = world.runner.run_analysis("job-1")

    assert world.log == ["P0", "P1", "P2", "P3", "P5", "P7", "P8"]
    assert report.state is DocumentState.AWAITING_VALIDATION


# --- P3-10, SEQ-03 : type de document pendant la revue ---------------------------------------------


def _with_kind(world: World, kind: DocumentKind) -> None:
    book = _book(world)
    world.ports.state_store.save_book(book.model_copy(update={"document_kind": kind}))


def test_article_to_book_reruns_p4_to_p8() -> None:
    """Vérifie P3-10 : passer d'`article` à `book` pendant la revue relance P4 à P8, puis attend la validation."""
    world = _world()
    job = world.ports.state_store.get_job("job-1")
    assert job is not None
    job.steps = [
        JobStep(step=s.step, status=StepStatus.SKIPPED) if s.step in {"P4", "P6"} else s
        for s in job.steps
    ]
    world.ports.state_store.save_job(job)
    world.runner.run_analysis("job-1")
    _with_kind(world, DocumentKind.ARTICLE)
    world.log.clear()

    report = world.runner.change_document_kind("job-1", DocumentKind.BOOK)

    assert world.log == ["P4", "P5", "P6", "P7", "P8"]
    assert report.state is DocumentState.AWAITING_VALIDATION
    book = _book(world)
    assert book.document_kind is DocumentKind.BOOK
    assert "document_kind" in book.validation.changed


def test_book_to_article_skips_p4_p6_and_reruns_p7_p8() -> None:
    """Vérifie P3-10 : passer de `book` à `article` met P4 et P6 à `skipped` et relance P7 et P8."""
    world = _world()
    world.runner.run_analysis("job-1")
    _with_kind(world, DocumentKind.BOOK)
    world.log.clear()

    world.runner.change_document_kind("job-1", DocumentKind.ARTICLE)

    assert world.log == ["P7", "P8"]
    job = world.ports.state_store.get_job("job-1")
    assert job is not None
    statuses = {s.step: s.status for s in job.steps}
    assert (statuses["P4"], statuses["P6"]) == (StepStatus.SKIPPED, StepStatus.SKIPPED)
    assert _book(world).document_kind is DocumentKind.ARTICLE


def test_kind_change_outside_review_is_refused() -> None:
    """Vérifie P3-10 : le type ne se change que pendant la revue."""
    world = _world()

    with pytest.raises(InvalidStateTransitionError):
        world.runner.change_document_kind("job-1", DocumentKind.ARTICLE)


def test_same_kind_changes_nothing() -> None:
    """Vérifie P3-10 : choisir le type déjà en place ne relance rien."""
    world = _world()
    world.runner.run_analysis("job-1")
    _with_kind(world, DocumentKind.BOOK)
    world.log.clear()

    world.runner.change_document_kind("job-1", DocumentKind.BOOK)

    assert world.log == []


def test_article_toc_cannot_be_revised() -> None:
    """Vérifie SEQ-03 : la revue d'un article ne porte pas sur une TDM."""
    world = _world()
    world.runner.run_analysis("job-1")
    _with_kind(world, DocumentKind.ARTICLE)

    with pytest.raises(InvalidStateTransitionError, match="article"):
        world.runner.revise_toc("job-1", _toc(TocEntryStatus.VERIFIED))


def test_article_ignores_a_leftover_toc_ratio() -> None:
    """Vérifie SEQ-09, P3-10 : pour un article, une TDM restée d'un ancien classement `book` ne lève pas d'alerte de ratio."""
    book = Book(
        slug=SLUG,
        sha256="a" * 64,
        original_filename="x.pdf",
        owner_id="u1",
        toc=_toc(TocEntryStatus.MISSING, TocEntryStatus.FUZZY),
        document_kind=DocumentKind.ARTICLE,
    )

    assert findings_from_book(book).verified_ratio is None


# --- P8-08 ------------------------------------------------------------------------------------


_BOX = BoundingBox(left=0.1, top=0.3, right=0.9, bottom=0.6)


def _write_tree_and_docling(world: World, texts: list[str]) -> None:
    pages = [
        ExtractedPage(
            index=i,
            blocks=[ExtractedBlock(type=BlockType.TITLE, level=1, text=t, page=i, bbox=_BOX)],
            engine="text_layer",
            confidence=1.0,
        )
        for i, t in enumerate(texts, start=1)
    ]
    write_json(
        world.ports.storage,
        paths.step_file(SLUG, 1, "P5", "docling.json"),
        DoclingExtraction(slug=SLUG, version=1, pages=pages),
    )
    nodes = []
    offset = 0
    for i, t in enumerate(texts, start=1):
        start = offset
        end = start + len(t)
        nodes.append(
            Node(
                id=f"n{i}",
                kind=NodeKind.CHAPTER,
                title=t,
                level=1,
                page_start=i,
                page_end=i,
                char_start=start,
                char_end=end,
                tokens_own=max(end - start, 1),
                tokens_total=max(end - start, 1),
                summarizable=True,
            )
        )
        offset = end + 1
    write_json(
        world.ports.storage,
        paths.step_file(SLUG, 1, "P7", "tree.json"),
        StructureTree(slug=SLUG, version=1, roots=nodes),
    )


def test_plan_edit_during_review_is_revalidated_and_marked_manual() -> None:
    """Vérifie P8-08 : un plan modifié à la main pendant la revue est revalidé (P8-05)
    et enregistré avec la provenance `manual`."""
    world = _world(
        config=load_config({"steps": {"summary_plan": {"min_tokens": 1, "max_tokens": 100}}})
    )
    world.runner.run_analysis("job-1")
    _write_tree_and_docling(world, ["Chapitre un", "Chapitre deux"])
    edited = SummaryPlan(
        strategy=SummaryStrategy.CHAPTERS,
        rationale="édité à la main",
        units=[
            SummaryUnit(
                id="u01",
                kind=UnitKind.NODE,
                title="Chapitre un",
                nodes=["n1"],
                tokens=1,
                rationale="r",
            ),
            SummaryUnit(
                id="u02",
                kind=UnitKind.NODE,
                title="Chapitre deux",
                nodes=["n2"],
                tokens=1,
                rationale="r",
            ),
        ],
        levels=[],
        source=Provenance.EXTRACTED,
    )

    report = world.runner.revise_plan("job-1", edited)

    assert report.state is DocumentState.AWAITING_VALIDATION
    book = _book(world)
    assert book.summary_plan is not None
    assert book.summary_plan.source is Provenance.MANUAL
    assert book.summary_plan.corrected is False
    assert "summary_plan" in book.validation.changed
    stored = read_model(
        world.ports.storage, paths.step_file(SLUG, 1, "P8", "plan.json"), SummaryPlanResult
    )
    assert stored.schema_version
    assert stored.plan.source is Provenance.MANUAL


def test_plan_edit_with_missing_coverage_is_refused() -> None:
    """Vérifie P8-08, P8-05 : un plan modifié à la main qui viole un invariant (ici une
    couverture incomplète) est **refusé**, et le plan enregistré reste inchangé.

    P8-05 autorise « corriger ou rejeter ». Reconstruire est la bonne réponse à la
    sortie d'un modèle, qui n'a personne à prévenir ; devant un plan révisé à la main,
    c'est jeter en silence les fusions et les scissions que la personne vient de faire.
    Elle doit l'apprendre, et son travail ne doit pas être remplacé (décision de T-058,
    partagée par la CLI et l'API)."""
    world = _world()
    world.runner.run_analysis("job-1")
    _write_tree_and_docling(world, ["Chapitre un", "Chapitre deux"])
    edited = SummaryPlan(
        strategy=SummaryStrategy.CHAPTERS,
        rationale="édité à la main, incomplet",
        units=[
            SummaryUnit(
                id="u01",
                kind=UnitKind.NODE,
                title="Chapitre un",
                nodes=["n1"],
                tokens=1,
                rationale="r",
            )
        ],
        levels=[],
        source=Provenance.EXTRACTED,
    )

    before = _book(world).summary_plan

    with pytest.raises(InvalidSummaryPlanError):
        world.runner.revise_plan("job-1", edited)

    assert _book(world).summary_plan == before


def test_plan_can_only_be_revised_during_review() -> None:
    """Vérifie P8-08 : le plan ne peut être révisé qu'en revue (document `awaiting_validation`)."""
    world = _world()

    with pytest.raises(InvalidStateTransitionError):
        world.runner.revise_plan(
            "job-1",
            SummaryPlan(
                strategy=SummaryStrategy.SINGLE,
                rationale="r",
                units=[],
                levels=[],
                source=Provenance.MANUAL,
            ),
        )
