"""Tests de `delonghi translate DOC --node NODE_ID --to LANG [--profile ID]`
(P11-07).

`translate_target` (le cœur P11, déjà livré et testé par T-034) est remplacé par
un faux : seul le branchement CLI (arguments, construction du `StepContext`, code
de sortie, sortie JSON/texte) est exercé ici, pas la logique de traduction."""

from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

from delonghi.cli.main import app
from delonghi.cli.pipeline import pipeline_context
from delonghi.core.models import DocumentState
from delonghi.core.models.enums import TranslationTargetType
from delonghi.core.models.provenance import GeneratedBy
from delonghi.core.models.translation import Translation
from delonghi.core.steps.base import StepContext
from tests.unit.cli.conftest import (
    FullEnv,
    full_fake_registry_factory,
    full_fake_steps,
    seed_document,
)

runner = CliRunner()
SLUG = "translate-test-deadbeef"


def _seed(env: FullEnv, state: DocumentState) -> None:
    with pipeline_context(
        env.runs_dir,
        None,
        registry_factory=full_fake_registry_factory,
        steps=full_fake_steps(env.log, formats_log=env.formats_log),
    ) as pc:
        seed_document(pc, SLUG, state=state)


def _fake_translation(target_id: str, target_lang: str, profile_id: str) -> Translation:
    return Translation(
        id=f"t-{target_id}",
        target_type=TranslationTargetType.SUMMARY,
        target_id=target_id,
        source_lang="fra",
        target_lang=target_lang,
        text="translated text",
        profile_id=profile_id,
        generated_by=GeneratedBy(provider="fake", model="fake", prompt_version="v1"),
    )


def test_translate_calls_translate_target_with_the_given_arguments(
    full_env: FullEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vérifie P11-07 : `delonghi translate DOC --node NODE_ID --to LANG --profile ID`
    appelle `translate_target` avec un `StepContext` P11 et ces arguments."""
    _seed(full_env, DocumentState.COMPLETED)
    calls: list[tuple[str, str, str, str, str]] = []

    def fake_translate_target(
        ctx: StepContext, target_id: str, target_lang: str, profile_id: str = "default"
    ) -> Translation:
        assert isinstance(ctx, StepContext)
        calls.append((ctx.slug, ctx.step_id, target_id, target_lang, profile_id))
        return _fake_translation(target_id, target_lang, profile_id)

    monkeypatch.setattr("delonghi.cli.commands.translate.translate_target", fake_translate_target)

    result = runner.invoke(
        app,
        [
            "translate",
            SLUG,
            "--node",
            "n1",
            "--to",
            "eng",
            "--profile",
            "custom",
            "--runs-dir",
            str(full_env.runs_dir),
            "--json",
        ],
    )

    assert result.exit_code == 0, result.output
    assert calls == [(SLUG, "P11", "n1", "eng", "custom")]
    data = json.loads(result.output)
    assert data["target_id"] == "n1"
    assert data["target_lang"] == "eng"
    assert data["profile_id"] == "custom"


def test_translate_defaults_the_profile(full_env: FullEnv, monkeypatch: pytest.MonkeyPatch) -> None:
    """Vérifie P11-07 : sans `--profile`, le profil par défaut (`default`) est utilisé."""
    _seed(full_env, DocumentState.GENERATION_SCHEDULED)
    calls: list[str] = []

    def fake_translate_target(
        ctx: StepContext, target_id: str, target_lang: str, profile_id: str = "default"
    ) -> Translation:
        calls.append(profile_id)
        return _fake_translation(target_id, target_lang, profile_id)

    monkeypatch.setattr("delonghi.cli.commands.translate.translate_target", fake_translate_target)

    result = runner.invoke(
        app,
        ["translate", SLUG, "--node", "n1", "--to", "ara", "--runs-dir", str(full_env.runs_dir)],
    )

    assert result.exit_code == 0, result.output
    assert calls == ["default"]


@pytest.mark.parametrize(
    "state", [DocumentState.ANALYSIS_PENDING, DocumentState.AWAITING_VALIDATION]
)
def test_translate_requires_a_validated_document(full_env: FullEnv, state: DocumentState) -> None:
    """Vérifie P11-07 : la traduction exige un document validé (`generation_scheduled`,
    `generation_running` ou `completed`) ; sinon, erreur `VALIDATION_REQUIRED` (code 1)."""
    _seed(full_env, state)

    result = runner.invoke(
        app,
        ["translate", SLUG, "--node", "n1", "--to", "eng", "--runs-dir", str(full_env.runs_dir)],
    )

    assert result.exit_code == 1, result.output


def test_translate_rejects_an_unsupported_language(full_env: FullEnv) -> None:
    """Vérifie P11-07 : `--to` doit être une langue parmi `fra`/`eng`/`ara`
    (`SUPPORTED_LANGUAGES`), sinon erreur d'usage (code 2)."""
    _seed(full_env, DocumentState.COMPLETED)

    result = runner.invoke(
        app,
        ["translate", SLUG, "--node", "n1", "--to", "deu", "--runs-dir", str(full_env.runs_dir)],
    )

    assert result.exit_code == 2, result.output
