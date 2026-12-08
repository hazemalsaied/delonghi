"""Ingestion jobs and requests (§14.2)."""

from __future__ import annotations

from pydantic import AwareDatetime, JsonValue
from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel, PersistedModel, Slug, StepId
from delonghi.core.models.enums import (
    JobMode,
    LlmSchedule,
    RequestStatus,
    ReviewGate,
    Sequence,
    StepStatus,
)


class StepError(CoreModel):
    """Error recorded for a failed step (STEP-07)."""

    code: str
    message: str
    trace: str | None = None


class JobStep(CoreModel):
    step: StepId
    status: StepStatus = StepStatus.PENDING
    scheduled_for: AwareDatetime | None = None
    started_at: AwareDatetime | None = None
    ended_at: AwareDatetime | None = None
    artifact_uris: list[str] = PydanticField(default_factory=list)
    error: StepError | None = None
    request: dict[str, JsonValue] | None = None
    """SCH-10: the parameters of the request that created this step, if any.

    Empty for a step running in the normal course of a sequence. It exists so a
    deferred step can be resumed with what was actually asked for: a one-off
    translation (P11-07) must be deferred when the job is `off_peak` and the hour
    is peak (SCH-03), and the Cloud Scheduler resume (SCH-05) only sees the job.
    """


class IngestionJob(PersistedModel):
    id: str
    slug: Slug
    version: int = PydanticField(ge=1)
    user_id: str
    mode: JobMode
    batch_id: str | None = None
    config: dict[str, JsonValue] = PydanticField(
        default_factory=dict, description="Resolved pipeline configuration."
    )
    llm_schedule: LlmSchedule
    review_gate: ReviewGate
    status: StepStatus
    sequence: Sequence
    steps: list[JobStep] = PydanticField(default_factory=list)
    created_at: AwareDatetime


class RightsDeclaration(CoreModel):
    text: str
    declared_at: AwareDatetime


class IngestionRequest(PersistedModel):
    """Ingestion request from a `tester`, validated by an `admin` (ROLE-02)."""

    id: str
    user_id: str
    upload_uri: str
    config: dict[str, JsonValue] = PydanticField(default_factory=dict)
    rights_declaration: RightsDeclaration
    status: RequestStatus = RequestStatus.PENDING
    admin_comment: str | None = None
    job_id: str | None = None
