"""Structured output of the LLM judge (QA-09, `prompts/eval_summary_judge.v1.md`).

A plain pydantic model, not one of `delonghi.core.models`: it is consumed only by
this side benchmark, never by the delivered pipeline (which never judges its own
summaries at runtime).
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class JudgeScore(BaseModel):
    fidelity: float = Field(ge=0.0, le=1.0, description="Faithfulness to the source text.")
    coverage: float = Field(ge=0.0, le=1.0, description="Coverage of the source's key content.")
    rationale: str = Field(min_length=1)
