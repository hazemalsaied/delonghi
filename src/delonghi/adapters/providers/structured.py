"""Structured output validation with one retry (AI-04).

Adapters validate the response *inside* the recorded call (`validate_output`), so an
invalid output is recorded and traced as an error generation with its message
(OBS-14, USE-07). `complete_validated` then asks the model once more, with its
previous answer and the validation errors (prompt `ai04_invalid_output_retry`);
a second failure raises `INVALID_MODEL_OUTPUT`. Shared by every `LLMProvider` and
`VisionProvider` adapter; messages use the OpenAI chat format (text or image parts).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from pydantic import BaseModel, JsonValue, ValidationError

from delonghi.core.errors import InvalidModelOutputError
from delonghi.core.prompts import Prompt, PromptRegistry

RETRY_PROMPT = ("ai04_invalid_output_retry", 1)

Message = dict[str, Any]
"""OpenAI chat message: `{"role": ..., "content": str | list[part]}`."""


class OutputValidationError(Exception):
    """Raised inside the recorded call when the output does not match the schema."""

    def __init__(self, text: str, error: ValidationError) -> None:
        super().__init__(f"output does not match {error.title}:\n{format_errors(error)}")
        self.text = text
        self.error = error


def default_retry_prompt() -> Prompt:
    return PromptRegistry.from_repository().get(*RETRY_PROMPT)


def format_errors(error: ValidationError) -> str:
    lines = []
    for item in error.errors(include_url=False):
        location = ".".join(str(part) for part in item["loc"]) or "(root)"
        lines.append(f"- {location}: {item['msg']}")
    return "\n".join(lines)


def validate_output(text: str, schema: type[BaseModel] | None) -> BaseModel | None:
    """Parse `text` into `schema`; raise `OutputValidationError` (to be raised inside the call)."""
    if schema is None:
        return None
    try:
        return schema.model_validate_json(text)
    except ValidationError as exc:
        raise OutputValidationError(text, exc) from exc


def complete_validated[R](
    call: Callable[[Sequence[Message], Mapping[str, JsonValue]], R],
    messages: Sequence[Message],
    *,
    label: str,
    retry_prompt: Prompt,
) -> R:
    """Run `call`; on an invalid structured output, retry once with the errors (AI-04)."""
    try:
        return call(messages, {})
    except OutputValidationError as first:
        retry = retry_prompt.render(errors=format_errors(first.error))
        retry_messages = [
            *messages,
            {"role": "assistant", "content": first.text},
            {"role": "user", "content": retry.user},
        ]
    try:
        return call(retry_messages, {"ai04_retry_prompt": f"{retry.name}.{retry.version}"})
    except OutputValidationError as second:
        raise InvalidModelOutputError(f"{label}: {second}") from second


def message_text(message: Message) -> str:
    """Text of a message, ignoring image parts (for token estimation, AI-05)."""
    content = message["content"]
    if isinstance(content, str):
        return content
    return " ".join(part.get("text", "") for part in content if part.get("type") == "text")
