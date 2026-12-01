"""P8 — `summary_plan`: the `light` model proposes a plan, the code enforces its
invariants (P8-01 to P8-09, ADR-009).

Reads `tree.json` (P7) and `docling.json` (P5): `tree.json` alone has no text, only
character ranges (not listed as an extra input by `SPEC.md`'s original P8 entry — a
drafting omission corrected alongside this ticket, §22 history). The prompt is given
every summarizable node (any depth, P7's `tokens_own`, and the first 100 words of its
own text) and the `min_tokens`/`max_tokens` thresholds (P8-01); no embeddings are
computed (P8-04). `delonghi.core.plan.invariants.check_and_correct` enforces P8-05,
replacing the model's plan outright with a deterministic one when it is invalid,
rather than patching it up field by field — simpler, and no less correct, since an
invalid plan already means the model's specific grouping choices cannot be trusted.

An `article` (P8-09) never calls a model: a single `node` unit covers the single root
node `StructureStep` already builds for it, strategy `single`, level `book` only.
"""

from __future__ import annotations

from collections.abc import Sequence

from delonghi.core.artifacts import read_model, write_json
from delonghi.core.config import SummaryPlanConfig
from delonghi.core.docling_text import document_text_and_page_starts
from delonghi.core.errors import InvalidModelOutputError
from delonghi.core.models import (
    DoclingExtraction,
    DocumentKind,
    NodeKind,
    PlanDraft,
    Provenance,
    StructureTree,
    SummaryLevel,
    SummaryPlan,
    SummaryPlanResult,
    SummaryStrategy,
    SummaryUnit,
    UnitKind,
)
from delonghi.core.models.provenance import GeneratedBy
from delonghi.core.models.structure import Node
from delonghi.core.plan.invariants import check_and_correct, flatten_summarizable
from delonghi.core.ports import CallContext, ChatMessage, LLMRequest
from delonghi.core.prompts import PromptRegistry
from delonghi.core.steps.base import StepContext, StepResult

STEP_ID = "P8"
PLAN_FILE = "plan.json"
PLAN_PROMPT = ("p8_summary_plan", 1)
EXCERPT_WORDS = 100


def _own_range(node: Node) -> tuple[int, int]:
    end = node.children[0].char_start if node.children else node.char_end
    return node.char_start, end


def _excerpt(node: Node, full_text: str) -> str:
    start, end = _own_range(node)
    return " ".join(full_text[start:end].split()[:EXCERPT_WORDS])


def _levels(roots: Sequence[Node]) -> list[SummaryLevel]:
    has_part = any(node.kind is NodeKind.PART for node in flatten_summarizable(roots)) or any(
        _contains_part(node) for node in roots
    )
    levels = [SummaryLevel.UNIT]
    if has_part:
        levels.append(SummaryLevel.PART)
    levels.append(SummaryLevel.BOOK)
    return levels


def _contains_part(node: Node) -> bool:
    return node.kind is NodeKind.PART or any(_contains_part(c) for c in node.children)


class SummaryPlanStep:
    id = STEP_ID
    name = "summary_plan"
    depends_on: tuple[str, ...] = ("P5", "P7")

    def run(self, ctx: StepContext) -> StepResult:
        tree = read_model(ctx.storage, ctx.artifact_of("P7", "tree.json"), StructureTree)
        docling = read_model(ctx.storage, ctx.artifact_of("P5", "docling.json"), DoclingExtraction)
        full_text, _ = document_text_and_page_starts(docling.pages)

        book = ctx.ports.state_store.get_book(ctx.slug)
        if book is not None and book.document_kind is DocumentKind.ARTICLE:
            plan = self._article_plan(tree.roots)
        else:
            plan = self._planned(ctx, tree.roots, full_text)

        path = ctx.artifact(PLAN_FILE)
        write_json(
            ctx.storage, path, SummaryPlanResult(slug=ctx.slug, version=ctx.version, plan=plan)
        )
        if book is not None:
            ctx.ports.state_store.save_book(book.model_copy(update={"summary_plan": plan}))
        return StepResult(artifacts=[path])

    @staticmethod
    def _article_plan(roots: Sequence[Node]) -> SummaryPlan:
        """P8-09: no model call; a single unit covers the single root node."""
        root = roots[0]
        unit = SummaryUnit(
            id="u01",
            kind=UnitKind.NODE,
            title=root.title,
            nodes=[root.id],
            tokens=root.tokens_own,
            rationale="article: single unit covering the whole document (P8-09)",
        )
        return SummaryPlan(
            strategy=SummaryStrategy.SINGLE,
            rationale="article: no table of contents (P8-09)",
            units=[unit],
            levels=[SummaryLevel.BOOK],
            source=Provenance.EXTRACTED,
        )

    def _planned(self, ctx: StepContext, roots: Sequence[Node], full_text: str) -> SummaryPlan:
        settings: SummaryPlanConfig = ctx.config.steps.summary_plan
        flat = flatten_summarizable(roots)
        prompts = ctx.prompts or PromptRegistry.from_repository()
        rendered = prompts.get(*PLAN_PROMPT).render(
            nodes=[
                {
                    "id": node.id,
                    "kind": node.kind.value,
                    "title": node.title,
                    "level": node.level,
                    "tokens_own": node.tokens_own,
                    "excerpt": _excerpt(node, full_text),
                }
                for node in flat
            ],
            min_tokens=settings.min_tokens,
            max_tokens=settings.max_tokens,
        )
        response = ctx.ports.llm["light"].complete(
            LLMRequest(
                context=CallContext(slug=ctx.slug, version=ctx.version, step=STEP_ID),
                prompt_name=rendered.name,
                prompt_version=rendered.version,
                messages=[
                    ChatMessage(role="system", content=rendered.system),
                    ChatMessage(role="user", content=rendered.user),
                ],
                output_schema=PlanDraft,
            )
        )
        if not isinstance(response.parsed, PlanDraft):
            raise InvalidModelOutputError(f"{rendered.name}: no structured output")
        draft = response.parsed

        units = [
            SummaryUnit(
                id=u.id,
                kind=u.kind,
                title=u.title,
                nodes=u.nodes,
                tokens=u.tokens,
                rationale=u.rationale,
                parent_unit=u.parent_unit,
            )
            for u in draft.units
        ]
        corrected_units, corrected = check_and_correct(
            units, roots, full_text, min_tokens=settings.min_tokens, max_tokens=settings.max_tokens
        )
        return SummaryPlan(
            strategy=draft.strategy,
            rationale=draft.rationale,
            units=corrected_units,
            levels=_levels(roots),
            source=Provenance.GENERATED,
            generated_by=GeneratedBy(
                provider=response.provider, model=response.model, prompt_version=rendered.version
            ),
            corrected=corrected,
        )
