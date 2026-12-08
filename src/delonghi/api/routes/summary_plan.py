"""`GET` and `PUT /books/{slug}/summary-plan` — reading and revising the plan (P8-08).

A plan revised by hand must satisfy the same invariants as a generated one (P8-05). An
invalid plan is **refused**, not repaired: `check_and_correct` rebuilds a deterministic
plan when P8 gets a bad answer from a model, which is right for a model and wrong for a
person — it would silently throw away the merges and splits they just made.

The validation and the recording live in `delonghi.core.review_edits`, shared with
`SequenceRunner.revise_plan` which the CLI uses, so there is one rule. In particular the
plan is written to `08_summary_plan/plan.json`, where P9 reads it; a route that wrote it
only on the `Book` would see P9 summarize against the previous plan.

The structure is read from P7's artifact, not from `Book.structure`: no step ever sets
that field, so a route relying on it would answer 404 on every real document.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from pydantic import Field as PydanticField

from delonghi.api.auth import get_deps
from delonghi.api.permissions import require_role
from delonghi.api.routes.books import owned_book, visible_book
from delonghi.api.routes.jobs import latest_job_for
from delonghi.core.config import PipelineConfig
from delonghi.core.errors import JobNotFoundError, SummaryNotFoundError
from delonghi.core.models import SummaryPlan, SummaryUnit, User
from delonghi.core.models.enums import Role, SummaryLevel, SummaryStrategy
from delonghi.core.models.provenance import Provenance
from delonghi.core.review_edits import apply_plan_revision

router = APIRouter(tags=["summary-plan"])


class PlanInput(BaseModel):
    """A plan as a user may revise it: merges, splits and renamings (P8-08).

    Not a `SummaryPlan`: that model requires a `source`, which is the core\'s to set.
    Each unit\'s `tokens` is accepted but recomputed from the structure — a client has no
    reason to count tokens, and a wrong count must not be why a correct plan is refused.
    """

    strategy: SummaryStrategy
    rationale: str
    units: list[SummaryUnit] = PydanticField(default_factory=list)
    levels: list[SummaryLevel] = PydanticField(default_factory=list)


class PlanReplacement(BaseModel):
    plan: PlanInput


@router.get("/books/{slug}/summary-plan")
def get_summary_plan(
    slug: str,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> SummaryPlan:
    book = visible_book(deps, slug, user)
    if book.summary_plan is None:
        raise SummaryNotFoundError(f"no summary plan for document {slug!r}")
    return book.summary_plan


@router.put("/books/{slug}/summary-plan")
def replace_summary_plan(
    slug: str,
    replacement: PlanReplacement,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> SummaryPlan:
    """P8-08, P8-05: record a revised plan, or refuse it with `INVALID_SUMMARY_PLAN`.

    No step runs again: P8 is the last step of sequence A, so there is nothing
    downstream to invalidate and no event to publish.
    """
    book = owned_book(deps, slug, user)
    job = latest_job_for(deps, slug)
    if job is None:
        raise JobNotFoundError(f"no job for document {slug!r}")

    # The job\'s own configuration, not today\'s default: the bounds that apply are the
    # ones this document\'s plan was built with.
    settings = PipelineConfig.model_validate(job.config).steps.summary_plan
    plan = SummaryPlan(
        **replacement.plan.model_dump(exclude={"units"}),
        units=replacement.plan.units,
        source=Provenance.MANUAL,
    )
    edit = apply_plan_revision(
        deps.state_store,
        deps.storage,
        job,
        book,
        plan,
        min_tokens=settings.min_tokens,
        max_tokens=settings.max_tokens,
    )
    assert edit.book.summary_plan is not None
    return edit.book.summary_plan
