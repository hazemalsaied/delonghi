"""Tests de `delonghi export DOC [--format FMT...]` (P13-01, SCH-04)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from delonghi.cli.main import app
from delonghi.cli.pipeline import pipeline_context
from delonghi.core.models import DocumentState, StepStatus
from tests.unit.cli.conftest import (
    FullEnv,
    full_fake_registry_factory,
    full_fake_steps,
    patch_full_pipeline,
    seed_document,
)

runner = CliRunner()
SLUG = "export-test-deadbeef"

# P13 depends on P2, P3, P7, P9, P10, P11, P12 (SEQ-01's DEPENDS_ON): mark them `done`
# so that `export` can run P13 without hitting unrelated `DEPENDENCY_NOT_SATISFIED` errors.
_P13_DEPS_DONE = {s: StepStatus.DONE for s in ("P9", "P10", "P11", "P12")}


def _seed(env: FullEnv, state: DocumentState = DocumentState.COMPLETED) -> None:
    with pipeline_context(
        env.runs_dir,
        None,
        registry_factory=full_fake_registry_factory,
        steps=full_fake_steps(env.log, formats_log=env.formats_log),
    ) as pc:
        seed_document(pc, SLUG, state=state, step_overrides=_P13_DEPS_DONE)


def test_export_reruns_p13_with_the_configured_formats(full_env: FullEnv) -> None:
    """Vérifie P13-01 : sans `--format`, `export` relance P13 via l'orchestrateur avec
    les formats configurés par défaut (`ctx.config.steps.export.formats`)."""
    _seed(full_env)

    result = runner.invoke(app, ["export", SLUG, "--runs-dir", str(full_env.runs_dir), "--json"])

    assert result.exit_code == 0, result.output
    assert full_env.log == ["P13"]
    assert full_env.formats_log == [["json", "jsonl", "markdown", "tei"]]
    data = json.loads(result.output)
    assert data["step"] == "P13"
    assert data["status"] == "done"


def test_export_format_option_limits_this_call_only(full_env: FullEnv) -> None:
    """Vérifie P13-01 : `--format` (répétable) limite l'appel courant aux formats
    donnés, sans modifier la configuration persistée (un appel suivant sans
    `--format` retrouve les formats par défaut)."""
    _seed(full_env)

    limited = runner.invoke(
        app,
        [
            "export",
            SLUG,
            "--format",
            "json",
            "--format",
            "markdown",
            "--runs-dir",
            str(full_env.runs_dir),
        ],
    )
    assert limited.exit_code == 0, limited.output
    assert full_env.formats_log == [["json", "markdown"]]

    full_env.log.clear()
    full_env.formats_log.clear()
    default_again = runner.invoke(app, ["export", SLUG, "--runs-dir", str(full_env.runs_dir)])
    assert default_again.exit_code == 0, default_again.output
    assert full_env.formats_log == [["json", "jsonl", "markdown", "tei"]]


@pytest.mark.parametrize(
    "state", [DocumentState.ANALYSIS_PENDING, DocumentState.AWAITING_VALIDATION]
)
def test_export_requires_a_validated_document(full_env: FullEnv, state: DocumentState) -> None:
    """Vérifie P13-01 : l'export exige un document validé (`generation_scheduled`,
    `generation_running` ou `completed`) ; sinon, erreur `VALIDATION_REQUIRED` (code 1)."""
    _seed(full_env, state)

    result = runner.invoke(app, ["export", SLUG, "--runs-dir", str(full_env.runs_dir)])

    assert result.exit_code == 1, result.output


def test_export_exit_code_is_one_on_step_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vérifie P13-01 : si l'étape P13 échoue, `export` sort avec le code 1."""
    env = FullEnv(runs_dir=tmp_path / "runs")
    patch_full_pipeline(monkeypatch, env, failing="P13")
    with pipeline_context(
        env.runs_dir,
        None,
        registry_factory=full_fake_registry_factory,
        steps=full_fake_steps(env.log, formats_log=env.formats_log, failing="P13"),
    ) as pc:
        seed_document(pc, SLUG, state=DocumentState.COMPLETED, step_overrides=_P13_DEPS_DONE)

    result = runner.invoke(app, ["export", SLUG, "--runs-dir", str(env.runs_dir)])

    assert result.exit_code == 1, result.output
