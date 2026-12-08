"""Corrections made during the human review, persisted without being run (§5.3).

A review edit is two things that must not be confused: **recording** what the person
decided, and **re-running** what their decision invalidates. This module does the first
only, so that the three callers share one rule:

- the CLI runs both halves in one go (`SequenceRunner.revise_toc` and friends);
- the API records the edit and lets a worker re-run (ARCH-06 forbids it from running a
  step in the request cycle);
- the worker re-runs what it finds marked.

Recording means more than writing on the `Book`. Each step reads its input from the
artifact the previous one wrote: P7 rebuilds the structure from `06_toc/verified.json`
and P9 reads `08_summary_plan/plan.json`. A correction written only on the document
would be silently ignored by the re-run, which would rebuild from the uncorrected table
of contents — the defect this module exists to prevent.

Every edit here is guarded by the state: SEQ-06 and P3-10 both say "during review", and
SEQ-03 says an article has no table of contents to revise.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from delonghi.core import paths
from delonghi.core.artifacts import read_model, write_json
from delonghi.core.docling_text import document_text_and_page_starts
from delonghi.core.document_kind import ARTICLE_SKIPPED_STEPS, review_scope
from delonghi.core.errors import InvalidStateTransitionError, InvalidSummaryPlanError
from delonghi.core.job_status import with_status
from delonghi.core.models import (
    Book,
    DoclingExtraction,
    DocumentKind,
    DocumentState,
    IngestionJob,
    JobStep,
    Provenance,
    StepStatus,
    StructureTree,
    SummaryPlan,
    SummaryPlanResult,
    TocEntry,
    Validation,
    VerifiedToc,
)
from delonghi.core.plan.invariants import validate_plan
from delonghi.core.ports import StateStore, Storage
from delonghi.core.text.numerals import parse_page_number

TOC_RERUN_STEPS: tuple[str, ...] = ("P7", "P8")
"""SEQ-06: what a corrected table of contents invalidates."""

KIND_RERUN_BOOK: tuple[str, ...] = ("P4", "P5", "P6", "P7", "P8")
"""P3-10: `article` → `book`."""

VERIFIED_TOC_FILE = "verified.json"
PLAN_FILE = "plan.json"
STRUCTURE_FILE = "tree.json"
DOCLING_FILE = "docling.json"


@dataclass(frozen=True)
class ReviewEdit:
    """A recorded correction: the document, the job, and what must run again."""

    book: Book
    job: IngestionJob
    rerun: tuple[str, ...]


def _step_file(job: IngestionJob, step: str, name: str) -> str:
    return paths.step_file(job.slug, job.version, step, name)


def _merge(existing: Sequence[str], new: Sequence[str]) -> list[str]:
    return list(dict.fromkeys([*existing, *new]))


def _changed(book: Book, element: str) -> Validation:
    """SEQ-05: remember the element for the validation that will come later."""
    return Validation(
        validated_by=book.validation.validated_by,
        validated_at=book.validation.validated_at,
        changed=_merge(book.validation.changed, [element]),
        alerts=book.validation.alerts,
    )


EDITABLE_TOC_FIELDS = frozenset(
    {
        "id",
        "title",
        "level",
        "kind",
        "declared_page_raw",
        "declared_page_system",
        "declared_page_value",
        "pdf_page",
    }
)
"""What a person actually edits in the table of contents (UI-14).

Everything else belongs to the pipeline: `source` and `generated_by` are the provenance,
which the caller never gets to set, and `status`, `match_score` and `matched_text` are
P6's own measurements of how well each entry matched the extracted text.
"""


def _editable(entry: TocEntry) -> dict[str, object]:
    return entry.model_dump(include=set(EDITABLE_TOC_FIELDS))


def _same_entry(previous: TocEntry, incoming: TocEntry) -> bool:
    """Whether an entry came back untouched, comparing only what a person can edit.

    Comparing the whole model would make **every** entry of a real document look
    modified: a caller sends entries without a provenance and without P6's measurements,
    so those fields always differ. Re-saving an untouched entry as a human decision
    would then make it immune to every later automatic improvement (GEN-15) — the exact
    opposite of what this comparison is for.
    """
    return _editable(previous) == _editable(incoming)


def _carry_over_measurements(previous: TocEntry, incoming: TocEntry) -> TocEntry:
    """Keep P6's measurements on an entry a person edited.

    `status`, `match_score` and `matched_text` say how P6 matched the entry against the
    extracted text. A client has no way to recompute them, so dropping them would lose
    what UI-14 shows and what documents P6's work — and an absent `status` would make
    `findings_from_book` recompute a lower verified ratio, raising a quality alert
    (SEQ-09) against the person's own correction.
    """
    return incoming.model_copy(
        update={
            "status": incoming.status if incoming.status is not None else previous.status,
            "match_score": previous.match_score,
            "matched_text": previous.matched_text,
        }
    )


def _require_review(book: Book, what: str) -> None:
    if book.state is not DocumentState.AWAITING_VALIDATION:
        raise InvalidStateTransitionError(
            f"{what} can only be revised during review, not {book.state}"
        )


def _mark_due(job: IngestionJob, steps: Sequence[str], now: datetime) -> IngestionJob:
    """Mark the steps to run again, keeping everything else as it is.

    `scheduled` and not `pending`, because that is how the work is **found**: a worker
    woken by an event reads what is scheduled on the job (`worker.context
    .scheduled_steps`). `pending` is the state every step of a fresh job starts in, so
    it would say nothing about what this edit invalidated.

    A fresh `JobStep` rather than a status change: the previous run's timings, artifacts
    and error describe a run that no longer exists.
    """
    present = {entry.step for entry in job.steps}
    return job.model_copy(
        update={
            "steps": [
                JobStep(step=entry.step, status=StepStatus.SCHEDULED, scheduled_for=now)
                if entry.step in steps and entry.step in present
                else entry
                for entry in job.steps
            ]
        }
    )


def _rederive_declared_page(entry: TocEntry) -> TocEntry:
    """Re-read `declared_page_value` and `declared_page_system` from the printed number.

    The printed number is what a person corrects — « xii », « ٣٥ », « 60 ». Its numeric
    value and its numbering system are *derived* from it by `parse_page_number`, the same
    function P4 uses (P4-06). Taking them from the client instead would let a correction
    leave a contradictory entry behind: « xii » with the system `arabic` and no value,
    which P6 then drops from the offset decision points (P6-04, P6-07) and which every
    export would carry.

    A client cannot derive them itself without duplicating the parser, so it does not
    try; this is the one place the rule lives, shared by the API route and the CLI.
    """
    value, system = parse_page_number(entry.declared_page_raw or "")
    return entry.model_copy(update={"declared_page_value": value, "declared_page_system": system})


def apply_toc_revision(
    store: StateStore,
    storage: Storage,
    job: IngestionJob,
    book: Book,
    entries: Sequence[TocEntry],
    now: datetime,
) -> ReviewEdit:
    """SEQ-06, SEQ-03, P6-09: record a corrected table of contents.

    Only the entries that actually changed become `manual`: re-saving an untouched
    entry as a human decision would make it immune to every later automatic
    improvement (GEN-15), which is not what the person did.

    The corrected table is written to `06_toc/verified.json`, where P7 reads it. Writing
    it only on the `Book` would let the re-run rebuild the structure from the previous
    table.
    """
    _require_review(book, "the table of contents")
    if "toc" not in review_scope(book.document_kind):
        raise InvalidStateTransitionError("an article has no table of contents to revise (SEQ-03)")

    previous = {entry.id: entry for entry in book.toc}
    revised: list[TocEntry] = []
    for incoming in entries:
        entry = _rederive_declared_page(incoming)
        known = previous.get(entry.id)
        if known is not None and _same_entry(known, entry):
            # Untouched: kept exactly as the pipeline left it, provenance included.
            revised.append(known)
            continue
        edited = entry if known is None else _carry_over_measurements(known, entry)
        revised.append(
            edited.model_copy(update={"source": Provenance.MANUAL, "generated_by": None})
        )
    write_json(storage, _step_file(job, "P6", VERIFIED_TOC_FILE), VerifiedToc(entries=revised))

    book = book.model_copy(update={"toc": revised, "validation": _changed(book, "toc")})
    job = _mark_due(job, TOC_RERUN_STEPS, now)
    store.save_book(book)
    store.save_job(with_status(job))
    return ReviewEdit(book=book, job=job, rerun=TOC_RERUN_STEPS)


def apply_plan_revision(
    store: StateStore,
    storage: Storage,
    job: IngestionJob,
    book: Book,
    plan: SummaryPlan,
    *,
    min_tokens: int,
    max_tokens: int,
) -> ReviewEdit:
    """P8-08, P8-05: record a revised summary plan, or refuse it.

    An invalid plan is **refused**, never rebuilt. P8-05 allows "correct or reject", and
    rebuilding is the right answer to a bad answer from a model — but a plan revised by
    hand is somebody's work, and replacing it silently would discard the merges and
    splits they just made without a word.

    The structure comes from P7's artifact, not from `Book.structure`: no step ever sets
    that field. No step needs to run again — P8 is the last step of sequence A.
    """
    _require_review(book, "the summary plan")
    tree = read_model(storage, _step_file(job, "P7", STRUCTURE_FILE), StructureTree)
    # The clean text of the document, needed to recount a `split` unit's tokens and to
    # split a leaf that is still oversized (P8-06) — exactly what P8 itself works from.
    docling = read_model(storage, _step_file(job, "P5", DOCLING_FILE), DoclingExtraction)
    full_text, _ = document_text_and_page_starts(docling.pages)
    units = validate_plan(
        plan.units, tree.roots, full_text, min_tokens=min_tokens, max_tokens=max_tokens
    )
    if units is None:
        raise InvalidSummaryPlanError(
            "the revised plan violates an invariant of P8-05: every summarizable node "
            "must be covered exactly once, by consecutive nodes of the same part"
        )

    revised = plan.model_copy(
        update={
            "units": units,
            "source": Provenance.MANUAL,
            "generated_by": None,
            "corrected": False,
        }
    )
    write_json(
        storage,
        _step_file(job, "P8", PLAN_FILE),
        SummaryPlanResult(slug=book.slug, version=job.version, plan=revised),
    )
    book = book.model_copy(
        update={"summary_plan": revised, "validation": _changed(book, "summary_plan")}
    )
    store.save_book(book)
    return ReviewEdit(book=book, job=job, rerun=())


def apply_document_kind(
    store: StateStore,
    job: IngestionJob,
    book: Book,
    kind: DocumentKind,
    now: datetime,
) -> ReviewEdit:
    """P3-10: record a change of `document_kind` and mark what it invalidates.

    `article` → `book` re-runs P4 to P8. `book` → `article` skips P4 and P6 — an article
    has no table of contents to draft or verify — and re-runs P7 and P8.
    """
    _require_review(book, "the document kind")
    if book.document_kind is kind:
        return ReviewEdit(book=book, job=job, rerun=())

    present = {entry.step for entry in job.steps}
    if kind is DocumentKind.BOOK:
        rerun = tuple(step for step in KIND_RERUN_BOOK if step in present)
        job = _mark_due(job, rerun, now)
    else:
        rerun = TOC_RERUN_STEPS
        job = _mark_due(job, rerun, now)
        job = job.model_copy(
            update={
                "steps": [
                    JobStep(step=entry.step, status=StepStatus.SKIPPED)
                    if entry.step in ARTICLE_SKIPPED_STEPS
                    else entry
                    for entry in job.steps
                ]
            }
        )

    book = book.model_copy(
        update={"document_kind": kind, "validation": _changed(book, "document_kind")}
    )
    store.save_book(book)
    store.save_job(with_status(job))
    return ReviewEdit(book=book, job=job, rerun=rerun)
