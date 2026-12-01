"""Populates `REGISTRY` with every real step of sequence A (P0 to P8).

Sequence B's steps (P9 to P13) do not exist yet; they join `REGISTRY` with their own
tickets. Only core modules are imported here, consistently with every step itself:
none of them imports an adapter directly (ARCH-20 to ARCH-29).
"""

from __future__ import annotations

from delonghi.core.steps import REGISTRY
from delonghi.core.steps.p0_ingest import IngestStep
from delonghi.core.steps.p1_preanalysis.step import PreanalysisStep
from delonghi.core.steps.p2_cover import CoverStep
from delonghi.core.steps.p3_metadata import MetadataStep
from delonghi.core.steps.p4_toc_draft import TocDraftStep
from delonghi.core.steps.p5_extract import ExtractStep
from delonghi.core.steps.p6_toc_verify import TocVerifyStep
from delonghi.core.steps.p7_structure import StructureStep
from delonghi.core.steps.p8_summary_plan import SummaryPlanStep


def register_all() -> None:
    """Idempotent: safe to call more than once (e.g. once per CLI command)."""
    for step in (
        IngestStep(),
        PreanalysisStep(),
        CoverStep(),
        MetadataStep(),
        TocDraftStep(),
        ExtractStep(),
        TocVerifyStep(),
        StructureStep(),
        SummaryPlanStep(),
    ):
        REGISTRY[step.id] = step
