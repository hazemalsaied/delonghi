"""P9 — `summarize`: map-reduce summary generation (P9-01 to P9-09, GEN-18, ADR-010).

MAP: each plan unit (P8) is summarized on its own covered nodes' own text (their
`tokens_own` range, or a `split` unit's own sub-range) — never a node's children,
already covered by their own separate units (P9-07, inherited from P8's granularity).
REDUCE: unit summaries are combined into one summary per `part`-kind ancestor (when
`SummaryPlan.levels` includes `part`), then every part (or every unit directly, when
there is no `part` level) is combined into the final `book` summary (P9-01).

Every map/reduce/single prompt call shares the same `title`/`authors`/`output_language`
/`toc_outline` values for this document (computed once, not per call), placed first in
the rendered prompt by `prompts/p9_summarize_*.v1.md` themselves — the common prefix
a provider's context cache can reuse across every call of this run (P9-04).

A target length is capped by `max_summary_ratio` of its own source's `tokens_own` sum
before being sent to the model (P9-09 "prevails over" P9-06 for short texts): the
model is never asked for a length it structurally cannot reach without padding. The
`length_tolerance` (P9-06) is checked after the fact and only logged — not enforced,
since nothing short of another model call could fix an out-of-tolerance summary, and
these are soft targets, not an invariant.

An `article` (P9-08) skips the plan entirely: one `single` prompt call over the whole
document, one `book`-level summary — multi-pass chunking for an oversized article is
allowed by `SPEC.md` ("PEUT") but not implemented, a documented limitation.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor

from delonghi.core.artifacts import read_model, write_json
from delonghi.core.config import SummarizeConfig
from delonghi.core.docling_text import document_text_and_page_starts
from delonghi.core.errors import InvalidModelOutputError, UndeterminedLanguageError
from delonghi.core.models import (
    DoclingExtraction,
    DocumentKind,
    Summary,
    SummaryLevel,
    SummaryPlan,
    SummaryPlanResult,
    SummaryResult,
    SummaryText,
    SummaryUnit,
    UnitKind,
)
from delonghi.core.models.metadata import ExplicitMetadata
from delonghi.core.models.provenance import GeneratedBy
from delonghi.core.models.structure import Node, StructureTree
from delonghi.core.plan.invariants import flatten_summarizable, part_of
from delonghi.core.ports import CallContext, ChatMessage, LLMRequest, LLMResponse
from delonghi.core.prompts import PromptRegistry
from delonghi.core.steps.base import StepContext, StepResult
from delonghi.core.tokens import count_tokens

STEP_ID = "P9"
SUMMARIES_FILE = "summaries.json"
MAP_PROMPT = ("p9_summarize_map", 1)
REDUCE_PROMPT = ("p9_summarize_reduce", 1)
SINGLE_PROMPT = ("p9_summarize_single", 1)
BOOK_TARGET_ID = "book"

_LOGGER = logging.getLogger(__name__)


def _field_value(explicit: ExplicitMetadata, name: str, default: object) -> object:
    field = explicit.fields.get(name)
    return field.value if field is not None else default


def _title_and_authors(explicit: ExplicitMetadata, fallback_title: str) -> tuple[str, str]:
    title = _field_value(explicit, "title", fallback_title)
    authors = _field_value(explicit, "authors", [])
    authors_text = (
        ", ".join(str(a) for a in authors) if isinstance(authors, list) and authors else "?"
    )
    return str(title), authors_text


def _toc_lines(nodes: Sequence[Node], depth: int = 0) -> list[str]:
    lines: list[str] = []
    for node in nodes:
        if node.title:
            lines.append("  " * depth + f"- {node.title}")
        lines.extend(_toc_lines(node.children, depth + 1))
    return lines


def _toc_outline(roots: Sequence[Node]) -> str:
    return "\n".join(_toc_lines(roots))


def _own_range(node: Node) -> tuple[int, int]:
    end = node.children[0].char_start if node.children else node.char_end
    return node.char_start, end


def _own_text(node: Node, full_text: str) -> str:
    start, end = _own_range(node)
    return full_text[start:end]


def _capped_target(default_target: int, max_ratio: float, source_tokens: int) -> int:
    """P9-09: never ask for more than `max_ratio` of the source, even when P9-06's
    default target is larger (prevails over P9-06 for a short source)."""
    if source_tokens <= 0:
        return default_target
    return max(min(default_target, int(max_ratio * source_tokens)), 1)


def _within_tolerance(actual: int, target: int, tolerance: float) -> bool:
    return target * (1 - tolerance) <= actual <= target * (1 + tolerance)


def _check_tolerance(label: str, text: str, target: int, tolerance: float) -> None:
    """P9-06: logged, not enforced — a soft target, not an invariant to re-correct."""
    actual = count_tokens(text)
    if not _within_tolerance(actual, target, tolerance):
        _LOGGER.warning(
            "%s: summary is %d tokens, outside the ±%.0f%% tolerance of target %d",
            label,
            actual,
            tolerance * 100,
            target,
        )


class SummarizeStep:
    id = STEP_ID
    name = "summarize"
    depends_on: tuple[str, ...] = ("P3", "P5", "P7", "P8")

    def run(self, ctx: StepContext) -> StepResult:
        settings = ctx.config.steps.summarize
        docling = read_model(ctx.storage, ctx.artifact_of("P5", "docling.json"), DoclingExtraction)
        full_text, _ = document_text_and_page_starts(docling.pages)
        explicit = read_model(ctx.storage, ctx.artifact_of("P3", "explicit.json"), ExplicitMetadata)

        book = ctx.ports.state_store.get_book(ctx.slug)
        main_language = book.main_language if book is not None else None
        if main_language is None or main_language == "und":
            raise UndeterminedLanguageError(
                f"cannot write summaries (P9-03): main language is {main_language!r}"
            )
        language = main_language
        title, authors = _title_and_authors(explicit, ctx.slug)
        prompts = ctx.prompts or PromptRegistry.from_repository()

        if book is not None and book.document_kind is DocumentKind.ARTICLE:
            summaries = [self._single(ctx, prompts, settings, title, authors, language, full_text)]
        else:
            tree = read_model(ctx.storage, ctx.artifact_of("P7", "tree.json"), StructureTree)
            plan_result = read_model(
                ctx.storage, ctx.artifact_of("P8", "plan.json"), SummaryPlanResult
            )
            summaries = self._map_reduce(
                ctx, prompts, settings, title, authors, language, tree, full_text, plan_result.plan
            )

        path = ctx.artifact(SUMMARIES_FILE)
        write_json(
            ctx.storage,
            path,
            SummaryResult(slug=ctx.slug, version=ctx.version, summaries=summaries),
        )
        if book is not None:
            ctx.ports.state_store.save_book(book.model_copy(update={"summaries": summaries}))
        return StepResult(artifacts=[path])

    def _complete(
        self, ctx: StepContext, settings: SummarizeConfig, rendered: object
    ) -> LLMResponse:
        response = ctx.ports.llm[settings.model].complete(
            LLMRequest(
                context=CallContext(slug=ctx.slug, version=ctx.version, step=STEP_ID),
                prompt_name=rendered.name,  # type: ignore[attr-defined]
                prompt_version=rendered.version,  # type: ignore[attr-defined]
                messages=[
                    ChatMessage(role="system", content=rendered.system),  # type: ignore[attr-defined]
                    ChatMessage(role="user", content=rendered.user),  # type: ignore[attr-defined]
                ],
                output_schema=SummaryText,
            )
        )
        if not isinstance(response.parsed, SummaryText):
            raise InvalidModelOutputError(f"{rendered.name}: no structured output")  # type: ignore[attr-defined]
        return response

    def _single(
        self,
        ctx: StepContext,
        prompts: PromptRegistry,
        settings: SummarizeConfig,
        title: str,
        authors: str,
        language: str,
        full_text: str,
    ) -> Summary:
        """P9-08: one `single` call, one `book`-level summary, no plan involved."""
        target = _capped_target(
            settings.lengths_tokens.book, settings.max_summary_ratio, count_tokens(full_text)
        )
        rendered = prompts.get(*SINGLE_PROMPT).render(
            title=title,
            authors=authors,
            output_language=language,
            target_tokens=target,
            document_text=full_text,
        )
        response = self._complete(ctx, settings, rendered)
        text = response.parsed.summary  # type: ignore[union-attr]
        _check_tolerance(BOOK_TARGET_ID, text, target, settings.length_tolerance)
        return Summary(
            id=f"s-{BOOK_TARGET_ID}",
            target_id=BOOK_TARGET_ID,
            level=SummaryLevel.BOOK,
            language=language,
            text=text,
            generated_by=GeneratedBy(
                provider=response.provider, model=response.model, prompt_version=rendered.version
            ),
        )

    def _map_unit(
        self,
        ctx: StepContext,
        prompts: PromptRegistry,
        settings: SummarizeConfig,
        title: str,
        authors: str,
        language: str,
        toc: str,
        node_by_id: dict[str, Node],
        full_text: str,
        unit: SummaryUnit,
    ) -> Summary:
        if unit.kind is UnitKind.SPLIT:
            text = full_text[unit.char_start : unit.char_end]
        else:
            text = "\n".join(_own_text(node_by_id[node_id], full_text) for node_id in unit.nodes)
        target = _capped_target(
            settings.lengths_tokens.unit, settings.max_summary_ratio, unit.tokens
        )
        rendered = prompts.get(*MAP_PROMPT).render(
            title=title,
            authors=authors,
            output_language=language,
            toc_outline=toc,
            unit_title=unit.title,
            unit_path=unit.id,
            target_tokens=target,
            unit_text=text,
        )
        response = self._complete(ctx, settings, rendered)
        summary_text = response.parsed.summary  # type: ignore[union-attr]
        _check_tolerance(unit.id, summary_text, target, settings.length_tolerance)
        return Summary(
            id=f"s-{unit.id}",
            target_id=unit.id,
            level=SummaryLevel.UNIT,
            language=language,
            text=summary_text,
            generated_by=GeneratedBy(
                provider=response.provider, model=response.model, prompt_version=rendered.version
            ),
        )

    def _reduce(
        self,
        ctx: StepContext,
        prompts: PromptRegistry,
        settings: SummarizeConfig,
        title: str,
        authors: str,
        language: str,
        toc: str,
        level: SummaryLevel,
        target_id: str,
        target_title: str,
        children: Sequence[tuple[str, Summary]],
        source_tokens: int,
    ) -> Summary:
        default_target = (
            settings.lengths_tokens.part
            if level is SummaryLevel.PART
            else settings.lengths_tokens.book
        )
        target = _capped_target(default_target, settings.max_summary_ratio, source_tokens)
        rendered = prompts.get(*REDUCE_PROMPT).render(
            title=title,
            authors=authors,
            output_language=language,
            toc_outline=toc,
            level=level.value,
            target_title=target_title,
            target_tokens=target,
            child_summaries=[
                {"title": child_title, "text": child.text} for child_title, child in children
            ],
        )
        response = self._complete(ctx, settings, rendered)
        text = response.parsed.summary  # type: ignore[union-attr]
        _check_tolerance(target_id, text, target, settings.length_tolerance)
        return Summary(
            id=f"s-{target_id}",
            target_id=target_id,
            level=level,
            language=language,
            text=text,
            generated_by=GeneratedBy(
                provider=response.provider, model=response.model, prompt_version=rendered.version
            ),
        )

    def _map_reduce(
        self,
        ctx: StepContext,
        prompts: PromptRegistry,
        settings: SummarizeConfig,
        title: str,
        authors: str,
        language: str,
        tree: StructureTree,
        full_text: str,
        plan: SummaryPlan,
    ) -> list[Summary]:
        flat = flatten_summarizable(tree.roots)
        node_by_id = {node.id: node for node in flat}
        parts = part_of(tree.roots)
        toc = _toc_outline(tree.roots)

        with ThreadPoolExecutor(max_workers=settings.concurrency) as pool:
            futures = [
                (
                    unit,
                    pool.submit(
                        self._map_unit,
                        ctx,
                        prompts,
                        settings,
                        title,
                        authors,
                        language,
                        toc,
                        node_by_id,
                        full_text,
                        unit,
                    ),
                )
                for unit in plan.units
            ]
            unit_summaries = {unit.id: future.result() for unit, future in futures}

        summaries = list(unit_summaries.values())
        units_by_id = {unit.id: unit for unit in plan.units}

        part_order: list[str] = []
        by_part: dict[str, list[str]] = {}
        standalone: list[str] = []
        for unit in plan.units:
            part_id = parts.get(unit.nodes[0])
            if part_id is None:
                standalone.append(unit.id)
                continue
            by_part.setdefault(part_id, []).append(unit.id)
            if part_id not in part_order:
                part_order.append(part_id)

        book_sources: list[tuple[str, Summary]] = []
        if SummaryLevel.PART in plan.levels and part_order:
            for part_id in part_order:
                unit_ids = by_part[part_id]
                children = [(units_by_id[uid].title, unit_summaries[uid]) for uid in unit_ids]
                part_tokens = sum(units_by_id[uid].tokens for uid in unit_ids)
                part_title = node_by_id[part_id].title if part_id in node_by_id else part_id
                part_summary = self._reduce(
                    ctx,
                    prompts,
                    settings,
                    title,
                    authors,
                    language,
                    toc,
                    SummaryLevel.PART,
                    part_id,
                    part_title,
                    children,
                    part_tokens,
                )
                summaries.append(part_summary)
                book_sources.append((part_title, part_summary))
            book_sources += [(units_by_id[uid].title, unit_summaries[uid]) for uid in standalone]
        else:
            book_sources = [(unit.title, unit_summaries[unit.id]) for unit in plan.units]

        total_tokens = sum(unit.tokens for unit in plan.units)
        book_summary = self._reduce(
            ctx,
            prompts,
            settings,
            title,
            authors,
            language,
            toc,
            SummaryLevel.BOOK,
            BOOK_TARGET_ID,
            title,
            book_sources,
            total_tokens,
        )
        summaries.append(book_summary)
        return summaries
