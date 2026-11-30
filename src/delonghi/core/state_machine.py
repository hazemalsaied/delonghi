"""Document state machine (§5.3).

The spec lists the states; the allowed transitions below follow SEQ-01 to SEQ-08:
- A runs (`analysis_running`), then waits (`awaiting_validation`), or goes straight
  to B with `review_gate: auto` and no alert (SEQ-08);
- a TOC edit during review re-runs P7 and P8 (`awaiting_validation` → `analysis_running`, SEQ-06);
- validation starts B now or plans it off-peak (SEQ-07);
- a failed document can be relaunched; a completed one starts again as a new version.
"""

from __future__ import annotations

from delonghi.core.errors import InvalidStateTransitionError
from delonghi.core.models import DocumentState

S = DocumentState

TRANSITIONS: dict[DocumentState, frozenset[DocumentState]] = {
    S.ANALYSIS_PENDING: frozenset({S.ANALYSIS_RUNNING}),
    S.ANALYSIS_RUNNING: frozenset(
        {S.AWAITING_VALIDATION, S.GENERATION_SCHEDULED, S.GENERATION_RUNNING, S.FAILED}
    ),
    S.AWAITING_VALIDATION: frozenset(
        {S.ANALYSIS_RUNNING, S.GENERATION_SCHEDULED, S.GENERATION_RUNNING}
    ),
    S.GENERATION_SCHEDULED: frozenset({S.GENERATION_RUNNING, S.FAILED}),
    S.GENERATION_RUNNING: frozenset({S.COMPLETED, S.FAILED}),
    S.COMPLETED: frozenset({S.ANALYSIS_PENDING}),
    S.FAILED: frozenset({S.ANALYSIS_PENDING, S.ANALYSIS_RUNNING, S.GENERATION_RUNNING}),
}


def check_transition(source: DocumentState, target: DocumentState) -> None:
    if target not in TRANSITIONS[source]:
        raise InvalidStateTransitionError(f"document cannot go from {source} to {target}")
