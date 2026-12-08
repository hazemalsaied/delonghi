"""`POST /internal/pubsub/{event}`: start a Cloud Run Job from an event (API-06, ADR-031).

A Pub/Sub push subscription is the only legitimate caller. The route therefore
authenticates a **Google OIDC token** issued for the subscription's service
account, and never a Firebase token (API-06) — which is why API-02 names it as its
one exception.

It executes no pipeline step (ARCH-06): it decodes the event envelope (EVT-01),
maps the event to its worker job, and starts that job with the job id in
`DELONGHI_JOB_IDS`. An ad-hoc translation additionally carries its target, so the
worker translates what was asked rather than the default targets (P11-07).
"""

from __future__ import annotations

import base64
import binascii
import logging
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ValidationError

from delonghi.api.auth import get_deps
from delonghi.api.errors import APIError
from delonghi.core.events import GENERATION_REQUESTED, INGESTION_REQUESTED
from delonghi.core.logging import log_context
from delonghi.core.ports import Event

router = APIRouter(prefix="/internal", tags=["internal"])

_LOGGER = logging.getLogger("delonghi.api.internal")

TRIGGER_ROOT = "triggers"
"""Where handled deliveries are remembered, outside `runs/` and `uploads/`."""

ANALYSIS = "analysis"
GENERATION = "generation"

EVENT_SEQUENCE: dict[str, str] = {
    INGESTION_REQUESTED: ANALYSIS,
    GENERATION_REQUESTED: GENERATION,
}
"""EVT-01 §15: only these two events start a worker; the others are observational."""


class PushMessage(BaseModel):
    data: str = ""
    messageId: str = ""


class PushEnvelope(BaseModel):
    """What Pub/Sub POSTs to a push endpoint."""

    message: PushMessage
    subscription: str = ""


class TriggerResult(BaseModel):
    status: str
    execution: str | None = None


def require_pubsub_caller(request: Request, deps: Any = Depends(get_deps)) -> str:
    """API-06: only the subscription's service account may call this route.

    This is a FastAPI dependency, not a call inside the handler, so that it runs
    **before** the body is validated: an anonymous caller must be refused on its
    authentication and learn nothing about the expected payload. Inside the handler
    it would have answered 422 on a malformed body before ever checking the token.
    """
    header = request.headers.get("Authorization")
    if header is None or not header.startswith("Bearer "):
        raise APIError(401, "UNAUTHENTICATED", "missing or malformed Authorization header")
    token = header.removeprefix("Bearer ").strip()
    try:
        email = deps.oidc_verifier.verify(token, audience=deps.trigger_audience)
    except Exception as exc:
        raise APIError(401, "UNAUTHENTICATED", "invalid OIDC token") from exc
    # Fail closed: without a configured service account the route accepts nobody.
    # Accepting any verified OIDC caller would open job triggering to every Google
    # service account in existence, which API-06 forbids ("pas publiquement").
    if not deps.trigger_service_account:
        raise APIError(403, "FORBIDDEN", "no trigger service account is configured")
    if email != deps.trigger_service_account:
        raise APIError(403, "FORBIDDEN", f"{email} may not trigger a job")
    return str(email)


def _decode(envelope: PushEnvelope) -> Event:
    try:
        raw = base64.b64decode(envelope.message.data, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise APIError(422, "VALIDATION_ERROR", "message data is not valid base64") from exc
    try:
        return Event.model_validate_json(raw)
    except ValidationError as exc:
        raise APIError(422, "VALIDATION_ERROR", f"not an event envelope: {exc}") from exc


def _handled_marker(message_id: str) -> str:
    """Where a handled delivery is remembered (API-06).

    Keyed on the Pub/Sub `messageId`, which is what actually identifies a delivery —
    and kept out of the pipeline's own state, because API-06 limits this route to
    starting the job: it must not write step or document status.
    """
    return f"{TRIGGER_ROOT}/{message_id}"


def _already_handled(deps: Any, message_id: str) -> bool:
    if not message_id:
        return False
    try:
        return bool(deps.storage.exists(_handled_marker(message_id)))
    except ValueError:
        return False


def _remember(deps: Any, message_id: str) -> None:
    """Remember the delivery once its job really started, so a retry is a no-op."""
    if not message_id:
        return
    try:
        deps.storage.write(_handled_marker(message_id), b"")
    except ValueError:
        # Not improbable but certain against the *local* adapter, which only accepts
        # `runs/`: idempotence then degrades to Pub/Sub's own at-least-once delivery.
        # The deployed API uses `GcsStorage`, which accepts `triggers/`.
        _LOGGER.warning("could not remember delivery %s: idempotence is off", message_id)


@router.post("/pubsub/{event}", include_in_schema=False)
def trigger(
    event: str,
    body: PushEnvelope,
    caller: str = Depends(require_pubsub_caller),
    deps: Any = Depends(get_deps),
) -> TriggerResult:
    envelope = _decode(body)

    # NFR-40: the document and the job are bound onto every line emitted from here,
    # rather than interpolated into each message. An ignored event or a failed launch
    # is then findable by `slug` or by `job_id`, which is how one looks for it.
    with log_context(slug=envelope.slug):
        if envelope.event != event:
            raise APIError(
                422,
                "VALIDATION_ERROR",
                f"route is {event!r} but the envelope carries {envelope.event!r}",
            )

        sequence = EVENT_SEQUENCE.get(envelope.event)
        if sequence is None:
            # Acknowledge, so Pub/Sub stops redelivering an event nothing acts on.
            _LOGGER.info("ignored event %s", envelope.event)
            return TriggerResult(status="ignored")

        job_id = envelope.payload.get("job_id")
        if not isinstance(job_id, str) or not job_id:
            raise APIError(422, "VALIDATION_ERROR", f"{envelope.event} carries no job_id")

        with log_context(job_id=job_id):
            if deps.state_store.get_job(job_id) is None:
                # Acknowledge rather than retry: the job was purged, or never existed, and
                # launching would pay for an execution that has nothing to process.
                _LOGGER.warning("ignored event %s: the job no longer exists", envelope.event)
                return TriggerResult(status="ignored")

            if _already_handled(deps, body.message.messageId):
                _LOGGER.info("job already started, ignoring delivery %s", body.message.messageId)
                return TriggerResult(status="already-started")

            # Only the job ids travel here. A one-off translation's parameters live on the
            # `JobStep` (SCH-10), so they survive an off-peak deferral, which an override
            # would not: the Cloud Scheduler resume never sees this request.
            env = {"DELONGHI_JOB_IDS": job_id}

            job_name = deps.worker_jobs.get(sequence)
            if not job_name:
                raise APIError(500, "TRIGGER_UNCONFIGURED", f"no Cloud Run job for {sequence!r}")
            if deps.job_launcher is None:
                raise APIError(500, "TRIGGER_UNCONFIGURED", "no job launcher is configured")

            execution = deps.job_launcher.launch(
                job_name, args=[f"delonghi.worker.{sequence}"], env=env
            )
            # Remembered only after a successful launch, so a failed one is still retried.
            # A Cloud Run Job takes seconds to start and set its own status, while the
            # subscription's `minimum_backoff` is 10s: without this marker a redelivery in
            # that window would start a second, concurrent execution, re-running the
            # model-calling steps and doubling their cost (USE-06, NFR-01).
            _remember(deps, body.message.messageId)
            _LOGGER.info("%s started %s", caller, job_name)
            return TriggerResult(status="started", execution=execution)
