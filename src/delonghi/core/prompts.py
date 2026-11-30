"""Versioned prompts loaded from `prompts/{step}_{name}.v{n}.md` (STEP-04, OBS-08).

The repository is the only source of truth for prompts. A file has a YAML header
(`name`, `version`, `step`, `model_role`, `output_schema`, `variables`) and the
sections `## System`, `## User` and `## Output schema` (see `prompts/README.md`).
The prompt name and version travel with every model call (OBS-06).

Templates are rendered with Jinja2 in `StrictUndefined` mode (ADR-022).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

import yaml
from jinja2 import Environment, StrictUndefined, TemplateError
from pydantic import Field as PydanticField
from pydantic import ValidationError

from delonghi.core.errors import InvalidPromptError, PromptNotFoundError, PromptRenderError
from delonghi.core.models.base import CoreModel

REPOSITORY_PROMPTS = Path(__file__).resolve().parents[3] / "prompts"

_FILE_NAME = re.compile(r"^(?P<name>[a-z0-9]+(?:_[a-z0-9]+)*)\.v(?P<version>[1-9][0-9]*)\.md$")
_SECTION = re.compile(r"^## (.+?)\s*$", re.M)
_JINJA = Environment(undefined=StrictUndefined, autoescape=False, keep_trailing_newline=False)


class PromptHeader(CoreModel):
    name: str
    version: int = PydanticField(ge=1)
    step: str
    model_role: Literal["light", "strong", "vision"] | None = None
    """None for cross-cutting prompts (e.g. AI-04 retry)."""
    output_schema: str | None = None
    variables: list[str] = PydanticField(default_factory=list)


class Prompt(PromptHeader):
    system: str = ""
    user: str
    output_schema_example: str | None = None

    @property
    def version_label(self) -> str:
        """`v{n}`, as transmitted to the ledger and the tracer."""
        return f"v{self.version}"

    def render(self, **variables: object) -> RenderedPrompt:
        """Render `## System` and `## User` with exactly the declared variables (ADR-022)."""
        declared = set(self.variables)
        missing, extra = declared - variables.keys(), variables.keys() - declared
        if missing or extra:
            raise PromptRenderError(
                f"{self.name}.{self.version_label}: missing {sorted(missing)}, undeclared {sorted(extra)}"
            )
        try:
            system = _JINJA.from_string(self.system).render(**variables)
            user = _JINJA.from_string(self.user).render(**variables)
        except TemplateError as exc:
            raise PromptRenderError(f"{self.name}.{self.version_label}: {exc}") from exc
        return RenderedPrompt(
            name=self.name, version=self.version_label, system=system.strip(), user=user.strip()
        )


class RenderedPrompt(CoreModel):
    """Messages ready for an `LLMRequest`; `name` and `version` go with the call (OBS-06)."""

    name: str
    version: str
    system: str
    user: str


def parse_prompt(text: str, *, name: str, version: int) -> Prompt:
    if not text.startswith("---\n"):
        raise InvalidPromptError(f"{name}.v{version}: missing YAML header")
    end = text.find("\n---\n", 4)
    if end < 0:
        raise InvalidPromptError(f"{name}.v{version}: unterminated YAML header")
    try:
        header = PromptHeader.model_validate(yaml.safe_load(text[4:end]))
    except (yaml.YAMLError, ValidationError) as exc:
        raise InvalidPromptError(f"{name}.v{version}: invalid header: {exc}") from exc
    if (header.name, header.version) != (name, version):
        raise InvalidPromptError(f"{name}.v{version}: header says {header.name}.v{header.version}")

    body = text[end + len("\n---\n") :]
    titles = _SECTION.findall(body)
    chunks = _SECTION.split(body)[2::2]
    sections = {title: content.strip("\n") for title, content in zip(titles, chunks, strict=True)}
    if not sections.get("User", "").strip():
        raise InvalidPromptError(f"{name}.v{version}: missing '## User' section")
    return Prompt(
        **header.model_dump(),
        system=sections.get("System", ""),
        user=sections["User"],
        output_schema_example=sections.get("Output schema"),
    )


class PromptRegistry:
    def __init__(self, root: Path) -> None:
        self.root = root
        self._files: dict[tuple[str, int], Path] = {}
        for path in sorted(root.glob("*.md")):
            match = _FILE_NAME.match(path.name)
            if match:
                self._files[(match["name"], int(match["version"]))] = path
        self._cache: dict[tuple[str, int], Prompt] = {}

    @classmethod
    def from_repository(cls) -> PromptRegistry:
        return cls(REPOSITORY_PROMPTS)

    def names(self) -> list[str]:
        return sorted({name for name, _ in self._files})

    def versions(self, name: str) -> list[int]:
        return sorted(version for n, version in self._files if n == name)

    def get(self, name: str, version: int) -> Prompt:
        key = (name, version)
        if key not in self._cache:
            path = self._files.get(key)
            if path is None:
                raise PromptNotFoundError(f"no prompt {name}.v{version} in {self.root}")
            self._cache[key] = parse_prompt(
                path.read_text(encoding="utf-8"), name=name, version=version
            )
        return self._cache[key]

    def latest(self, name: str) -> Prompt:
        versions = self.versions(name)
        if not versions:
            raise PromptNotFoundError(f"no prompt named {name} in {self.root}")
        return self.get(name, versions[-1])
