"""`/books/{slug}/translations`: read translations, request one for a node (P11).

ARCH-06: translating is step P11, so it cannot run in the request cycle. The route
schedules P11 for now and publishes `generation.requested`; the generation worker
picks it up (ARCH-40, ARCH-44) exactly as it does for an off-peak resume.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from delonghi.api.auth import get_deps
from delonghi.api.permissions import require_role
from delonghi.api.routes.books import owned_book, visible_book
from delonghi.api.routes.jobs import latest_job_for
from delonghi.core.errors import JobNotFoundError
from delonghi.core.events import GENERATION_REQUESTED
from delonghi.core.models import Translation, User
from delonghi.core.models.base import LanguageCode
from delonghi.core.models.enums import Role
from delonghi.core.ports import Event
from delonghi.core.scheduling import mark_scheduled

router = APIRouter(tags=["translations"])

TRANSLATION_STEP = "P11"


class TranslationRequest(BaseModel):
    node_id: str
    target_lang: LanguageCode
    profile_id: str | None = None


class TranslationScheduled(BaseModel):
    job_id: str
    step: str
    scheduled_for: str


@router.get("/books/{slug}/translations")
def list_translations(
    slug: str,
    lang: str | None = None,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> list[Translation]:
    book = visible_book(deps, slug, user)
    if lang is None:
        return list(book.translations)
    return [item for item in book.translations if item.target_lang == lang]


@router.post("/books/{slug}/translations", status_code=202)
def request_translation(
    slug: str,
    body: TranslationRequest,
    user: User = Depends(require_role(Role.ONESHOT)),
    deps: Any = Depends(get_deps),
) -> TranslationScheduled:
    book = owned_book(deps, slug, user)
    job = latest_job_for(deps, book.slug)
    if job is None:
        raise JobNotFoundError(f"no job for document {slug!r}")

    now = deps.clock.now()
    # SCH-10: the request is persisted on the step, so that whoever runs it — the
    # generation worker now, or the Cloud Scheduler resume after an off-peak
    # deferral (SCH-03), which sees only the job — translates this target and not
    # the document's default languages (P11-07).
    mark_scheduled(
        deps.state_store,
        job,
        [TRANSLATION_STEP],
        now,
        request={
            "node_id": body.node_id,
            "target_lang": body.target_lang,
            "profile_id": body.profile_id,
        },
    )
    deps.event_publisher.publish(
        Event(
            event=GENERATION_REQUESTED,
            slug=book.slug,
            version=job.version,
            timestamp=now,
            payload={
                # §15's prescribed payload first, so the worker sees one single
                # shape for `generation.requested` whatever triggered it.
                "job_id": job.id,
                "llm_schedule": job.llm_schedule.value,
                "scheduled_for": now.isoformat(),
                "step": TRANSLATION_STEP,
                "node_id": body.node_id,
                "target_lang": body.target_lang,
                "profile_id": body.profile_id,
            },
        )
    )
    return TranslationScheduled(job_id=job.id, step=TRANSLATION_STEP, scheduled_for=now.isoformat())
