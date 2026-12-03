"""Populates `REGISTRY` with every real step of sequences A and B (P0 to P13).

Only core modules are imported here, consistently with every step itself: none of
them imports an adapter directly (ARCH-20 to ARCH-29).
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
from delonghi.core.steps.p9_summarize import SummarizeStep
from delonghi.core.steps.p10_thematic import ThematicStep
from delonghi.core.steps.p11_translate import TranslateStep
from delonghi.core.steps.p12_chunk import ChunkStep
from delonghi.core.steps.p13_export import ExportStep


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
        SummarizeStep(),
        ThematicStep(),
        TranslateStep(),
        ChunkStep(),
        ExportStep(),
    ):
        REGISTRY[step.id] = step
