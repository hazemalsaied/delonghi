"""Structured output validation with one retry (AI-04).

Adapters validate the response *inside* the recorded call (`validate_output`), so an
invalid output is recorded and traced as an error generation with its message
(OBS-14, USE-07). `complete_validated` then asks the model once more, with its
previous answer and the validation errors (prompt `ai04_invalid_output_retry`);
a second failure raises `INVALID_MODEL_OUTPUT`. Shared by every `LLMProvider` adapter.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from pydantic import BaseModel, JsonValue, ValidationError

from delonghi.core.errors import InvalidModelOutputError
from delonghi.core.ports import ChatMessage, LLMRequest, LLMResponse
from delonghi.core.prompts import Prompt, PromptRegistry

RETRY_PROMPT = ("ai04_invalid_output_retry", 1)

Call = Callable[[Sequence[ChatMessage], Mapping[str, JsonValue]], LLMResponse]
"""`(messages, extra generation metadata) -> response` for one logical call."""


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


def complete_validated(call: Call, request: LLMRequest, retry_prompt: Prompt) -> LLMResponse:
    try:
        return call(request.messages, {})
    except OutputValidationError as first:
        retry = retry_prompt.render(errors=format_errors(first.error))
        messages = [
            *request.messages,
            ChatMessage(role="assistant", content=first.text),
            ChatMessage(role="user", content=retry.user),
        ]
    try:
        return call(messages, {"ai04_retry_prompt": f"{retry.name}.{retry.version}"})
    except OutputValidationError as second:
        raise InvalidModelOutputError(
            f"{request.prompt_name}.{request.prompt_version}: {second}"
        ) from second
