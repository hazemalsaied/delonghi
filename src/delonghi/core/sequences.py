"""Sequences A (analysis) and B (generation) with human validation in between (§5.3, ADR-019).

- SEQ-01/02: A runs P0–P8 and leaves the document `awaiting_validation`; B (P9–P13)
  never starts before validation.
- SEQ-05: `validate` records author, time and the elements changed during review.
- SEQ-06: a TOC edit during review re-runs P7 and P8, then waits again.
- P8-08: a summary plan edit during review is revalidated (P8-05), no step re-run needed.
- SEQ-07: validation starts B now, or plans it (`generation_scheduled`) in `off_peak` mode.
- SEQ-08/09: with `review_gate: auto`, B starts without review unless a quality alert is raised.

Steps marked `skipped` in the job (e.g. P4 and P6 for an article) are not run.
Off-peak scheduling itself (T2) and the CLI/API entry points come with later tickets.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from pydantic import Field as PydanticField

from delonghi.core import paths
from delonghi.core.artifacts import read_model, write_json
from delonghi.core.docling_text import document_text_and_page_starts
from delonghi.core.document_kind import ARTICLE_SKIPPED_STEPS, review_scope
from delonghi.core.errors import InvalidStateTransitionError, ValidationRequiredError
from delonghi.core.models import (
    Book,
    DoclingExtraction,
    DocumentKind,
    DocumentState,
    IngestionJob,
    JobStep,
    LlmSchedule,
    Provenance,
    QualityAlert,
    ReviewGate,
    StepStatus,
    StructureTree,
    SummaryPlan,
    SummaryPlanResult,
    TocEntry,
    Validation,
    VerifiedToc,
)
from delonghi.core.models import Sequence as SequenceName
from delonghi.core.models.base import CoreModel
from delonghi.core.orchestrator import Orchestrator, StepOutcome
from delonghi.core.plan.invariants import check_and_correct
from delonghi.core.review import AnalysisFindings, findings_from_book, quality_alerts
from delonghi.core.scheduling import mark_scheduled, resume_time, steps_to_defer
from delonghi.core.state_machine import check_transition
from delonghi.core.steps import SEQUENCE_A, SEQUENCE_B

__all__ = ["SEQUENCE_A", "SEQUENCE_B", "SequenceReport", "SequenceRunner"]

FindingsFn = Callable[[IngestionJob, Book], AnalysisFindings]
TOC_RERUN_STEPS = ("P7", "P8")
KIND_RERUN_BOOK = ("P4", "P5", "P6", "P7", "P8")  # P3-10: article → book
VERIFIED_TOC_FILE = "verified.json"
PLAN_FILE = "plan.json"


class SequenceReport(CoreModel):
    state: DocumentState
    outcomes: list[StepOutcome] = PydanticField(default_factory=list)
    alerts: list[QualityAlert] = PydanticField(default_factory=list)


class SequenceRunner:
    def __init__(self, orchestrator: Orchestrator, *, findings: FindingsFn | None = None) -> None:
        self.orchestrator = orchestrator
        self.store = orchestrator.ports.state_store
        self.clock = orchestrator.ports.clock
        self.config = orchestrator.config
        self.findings: FindingsFn = findings or (lambda job, book: findings_from_book(book))

    # --- sequence A ------------------------------------------------------------------------------

    def run_analysis(self, job_id: str) -> SequenceReport:
        job, book = self._load(job_id)
        book = self._move(book, DocumentState.ANALYSIS_RUNNING)
        job.sequence = SequenceName.A
        self.store.save_job(job)
        outcomes = self._run(job_id, _runnable(job, SEQUENCE_A), book)
        if _failed(outcomes):
            return self._fail(book, outcomes)
        return self._after_analysis(job_id, outcomes, allow_auto=True)

    def revise_toc(self, job_id: str, toc: Sequence[TocEntry]) -> SequenceReport:
        """Apply a TOC edited during review, re-run P7 and P8, then wait again (SEQ-06)."""
        job, book = self._load(job_id)
        if book.state is not DocumentState.AWAITING_VALIDATION:
            raise InvalidStateTransitionError(
                f"TOC can only be revised during review, not {book.state}"
            )
        if "toc" not in review_scope(book.document_kind):
            raise InvalidStateTransitionError(
                "an article has no table of contents to revise (SEQ-03)"
            )
        ports = self.orchestrator.ports
        previous = {entry.id: entry for entry in book.toc}
        revised = [
            entry
            if previous.get(entry.id) == entry
            else entry.model_copy(update={"source": Provenance.MANUAL})
            for entry in toc
        ]
        write_json(
            ports.storage, _step_file(job, "P6", VERIFIED_TOC_FILE), VerifiedToc(entries=revised)
        )
        book.toc = revised
        book.validation = Validation(
            changed=_merge(book.validation.changed, ["toc"]), alerts=book.validation.alerts
        )
        book = self._move(book, DocumentState.ANALYSIS_RUNNING)
        outcomes = self._run(job_id, list(TOC_RERUN_STEPS), book)
        if _failed(outcomes):
            _, book = self._load(job_id)
            return self._fail(book, outcomes)
        return self._after_analysis(job_id, outcomes, allow_auto=False)

    def revise_plan(self, job_id: str, plan: SummaryPlan) -> SequenceReport:
        """Apply a summary plan edited during review (merge, split, rename), revalidated
        against P8-05, then wait again (P8-08). No step needs to re-run: P8 is the last
        of sequence A."""
        job, book = self._load(job_id)
        if book.state is not DocumentState.AWAITING_VALIDATION:
            raise InvalidStateTransitionError(
                f"the summary plan can only be revised during review, not {book.state}"
            )
        ports = self.orchestrator.ports
        tree = read_model(ports.storage, _step_file(job, "P7", "tree.json"), StructureTree)
        docling = read_model(
            ports.storage, _step_file(job, "P5", "docling.json"), DoclingExtraction
        )
        full_text, _ = document_text_and_page_starts(docling.pages)
        settings = self.config.steps.summary_plan
        units, corrected = check_and_correct(
            plan.units,
            tree.roots,
            full_text,
            min_tokens=settings.min_tokens,
            max_tokens=settings.max_tokens,
        )
        revised = plan.model_copy(
            update={"units": units, "source": Provenance.MANUAL, "corrected": corrected}
        )
        write_json(
            ports.storage,
            _step_file(job, "P8", PLAN_FILE),
            SummaryPlanResult(slug=book.slug, version=job.version, plan=revised),
        )
        book.summary_plan = revised
        book.validation = Validation(
            changed=_merge(book.validation.changed, ["summary_plan"]), alerts=book.validation.alerts
        )
        book = self._move(book, DocumentState.ANALYSIS_RUNNING)
        return self._after_analysis(job_id, [], allow_auto=False)

    def change_document_kind(self, job_id: str, kind: DocumentKind) -> SequenceReport:
        """Change `document_kind` during review and re-run the affected steps (P3-10).

        article → book: P4 to P8 run again. book → article: P4 and P6 become `skipped`,
        P7 and P8 run again. The document then waits for validation again.
        """
        job, book = self._load(job_id)
        if book.state is not DocumentState.AWAITING_VALIDATION:
            raise InvalidStateTransitionError(
                f"document kind can only change during review, not {book.state}"
            )
        if book.document_kind is kind:
            return SequenceReport(state=book.state, alerts=book.validation.alerts)
        if kind is DocumentKind.BOOK:
            rerun = [s for s in KIND_RERUN_BOOK if any(j.step == s for j in job.steps)]
            job.steps = [JobStep(step=s.step) if s.step in rerun else s for s in job.steps]
        else:
            rerun = list(TOC_RERUN_STEPS)
            job.steps = [
                JobStep(step=s.step, status=StepStatus.SKIPPED)
                if s.step in ARTICLE_SKIPPED_STEPS
                else s
                for s in job.steps
            ]
        self.store.save_job(job)
        book.document_kind = kind
        book.validation = Validation(
            changed=_merge(book.validation.changed, ["document_kind"]),
            alerts=book.validation.alerts,
        )
        book = self._move(book, DocumentState.ANALYSIS_RUNNING)
        outcomes = self._run(job_id, rerun, book)
        if _failed(outcomes):
            _, book = self._load(job_id)
            return self._fail(book, outcomes)
        return self._after_analysis(job_id, outcomes, allow_auto=False)

    # --- validation ------------------------------------------------------------------------------

    def validate(self, job_id: str, *, by: str, changed: Sequence[str] = ()) -> SequenceReport:
        """Record the human validation (SEQ-05) and start or plan sequence B (SEQ-07)."""
        job, book = self._load(job_id)
        if book.state is not DocumentState.AWAITING_VALIDATION:
            raise InvalidStateTransitionError(f"cannot validate a document in state {book.state}")
        book.validation = Validation(
            validated_by=by,
            validated_at=self.clock.now(),
            changed=_merge(book.validation.changed, changed),
            alerts=book.validation.alerts,
        )
        self.store.save_book(book)
        return self._start_generation(job, book)

    # --- sequence B ------------------------------------------------------------------------------

    def run_generation(self, job_id: str) -> SequenceReport:
        """Run B for a planned document, or relaunch a failed B (SEQ-02).

        B is reachable only through validation or the automatic gate, which either plan it
        (`generation_scheduled`) or start it (job sequence `B`). Anything else is refused.
        """
        job, book = self._load(job_id)
        planned = book.state is DocumentState.GENERATION_SCHEDULED
        failed_in_b = book.state is DocumentState.FAILED and job.sequence is SequenceName.B
        if not (planned or failed_in_b):
            raise ValidationRequiredError(
                f"document {book.slug} ({book.state}) has not been validated for generation"
            )
        return self._generate(job, book)

    # --- internals -------------------------------------------------------------------------------

    def _after_analysis(
        self, job_id: str, outcomes: list[StepOutcome], *, allow_auto: bool
    ) -> SequenceReport:
        job, book = self._load(job_id)
        alerts = quality_alerts(
            self.findings(job, book), self.config.steps.toc.verify.min_verified_ratio
        )
        book.validation = book.validation.model_copy(update={"alerts": alerts})
        if allow_auto and job.review_gate is ReviewGate.AUTO and not alerts:
            self.store.save_book(book)
            report = self._start_generation(job, book)
            return report.model_copy(update={"outcomes": outcomes + report.outcomes})
        book = self._move(book, DocumentState.AWAITING_VALIDATION)
        return SequenceReport(state=book.state, outcomes=outcomes, alerts=alerts)

    def _start_generation(self, job: IngestionJob, book: Book) -> SequenceReport:
        """SCH-03: for an `off_peak` job, defer only if `now` is actually peak time —
        not unconditionally. Without a pricing grid (`Ports.pricing_grid`), peak time
        cannot be determined, so generation runs now rather than deferring forever."""
        if job.llm_schedule is LlmSchedule.OFF_PEAK:
            grid = self.orchestrator.ports.pricing_grid
            if grid is not None:
                now = self.clock.now()
                scheduled_for = resume_time(grid, now)
                if scheduled_for is not None:
                    mark_scheduled(self.store, job, steps_to_defer(SEQUENCE_B), scheduled_for)
                    book = self._move(book, DocumentState.GENERATION_SCHEDULED)
                    return SequenceReport(state=book.state, alerts=book.validation.alerts)
        return self._generate(job, book)

    def _generate(self, job: IngestionJob, book: Book) -> SequenceReport:
        book = self._move(book, DocumentState.GENERATION_RUNNING)
        job = self._job(job.id)
        job.sequence = SequenceName.B
        self.store.save_job(job)
        outcomes = self._run(job.id, _runnable(job, SEQUENCE_B), book)
        if _failed(outcomes):
            return self._fail(book, outcomes)
        book = self._move(book, DocumentState.COMPLETED)
        return SequenceReport(state=book.state, outcomes=outcomes, alerts=book.validation.alerts)

    def _run(self, job_id: str, steps: list[str], book: Book) -> list[StepOutcome]:
        """Run steps; an error that prevents a step from starting fails the document, then propagates."""
        try:
            return self.orchestrator.run_steps(job_id, steps)
        except Exception:
            self._move(book, DocumentState.FAILED)
            raise

    def _fail(self, book: Book, outcomes: list[StepOutcome]) -> SequenceReport:
        book = self._move(book, DocumentState.FAILED)
        return SequenceReport(state=book.state, outcomes=outcomes)

    def _move(self, book: Book, target: DocumentState) -> Book:
        check_transition(book.state, target)
        book.state = target
        self.store.save_book(book)
        return book

    def _job(self, job_id: str) -> IngestionJob:
        return self.orchestrator.load_job(job_id)

    def _load(self, job_id: str) -> tuple[IngestionJob, Book]:
        job = self._job(job_id)
        book = self.store.get_book(job.slug)
        if book is None:
            raise InvalidStateTransitionError(f"no document {job.slug} for job {job_id}")
        return job, book


def _runnable(job: IngestionJob, sequence: tuple[str, ...]) -> list[str]:
    present = {s.step: s.status for s in job.steps}
    return [s for s in sequence if s in present and present[s] is not StepStatus.SKIPPED]


def _failed(outcomes: list[StepOutcome]) -> bool:
    return any(o.status is StepStatus.FAILED for o in outcomes)


def _merge(existing: Sequence[str], new: Sequence[str]) -> list[str]:
    return list(dict.fromkeys([*existing, *new]))


def _step_file(job: IngestionJob, step: str, name: str) -> str:
    return paths.step_file(job.slug, job.version, step, name)
