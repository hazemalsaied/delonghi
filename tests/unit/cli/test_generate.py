"""Tests de `delonghi generate DOC [--llm-schedule now|off-peak] [--wait]`
(SCH-08, SCH-09).

Les documents sont construits directement dans le `StateStore` (`seed_document`),
sans passer par `analyze`/`batch`/`validate` : seul le branchement CLI de
`generate` est exercé ici (lecture de l'état, `--wait`, `--llm-schedule`), pas la
logique de planification elle-même (déjà testée dans `test_sequences.py` et
`test_scheduling.py`)."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

from typer.testing import CliRunner

from delonghi.cli.main import app
from delonghi.cli.pipeline import pipeline_context
from delonghi.core.models import DocumentState, LlmSchedule, StepStatus
from tests.unit.cli.conftest import (
    FullEnv,
    full_fake_registry_factory,
    full_fake_steps,
    seed_document,
)

runner = CliRunner()
SLUG = "generate-test-deadbeef"


def _seed_scheduled(env: FullEnv, *, hours_until_resume: float = 2.0) -> None:
    with pipeline_context(
        env.runs_dir,
        None,
        registry_factory=full_fake_registry_factory,
        steps=full_fake_steps(env.log, formats_log=env.formats_log),
    ) as pc:
        now = pc.ports.clock.now()
        seed_document(
            pc,
            SLUG,
            state=DocumentState.GENERATION_SCHEDULED,
            llm_schedule=LlmSchedule.OFF_PEAK,
            step_overrides={"P9": StepStatus.SCHEDULED},
            scheduled_for={"P9": now + timedelta(hours=hours_until_resume)},
        )


def test_generate_without_flags_stays_pending_before_the_resume_time(
    full_env: FullEnv, tmp_path: Path
) -> None:
    """Vérifie SCH-09 : sans `--wait` ni `--llm-schedule`, tant que l'heure de reprise
    n'est pas atteinte, `generate` affiche l'état et l'heure de reprise (`resume_at`)
    et sort avec le code 3, sans exécuter la séquence B."""
    _seed_scheduled(full_env)

    result = runner.invoke(app, ["generate", SLUG, "--runs-dir", str(full_env.runs_dir), "--json"])

    assert result.exit_code == 3, result.output
    data = json.loads(result.output)
    assert data["slug"] == SLUG
    assert data["state"] == "generation_scheduled"
    assert "resume_at" in data
    assert full_env.log == []


def test_generate_wait_advances_the_clock_and_runs_generation(
    full_env: FullEnv, tmp_path: Path
) -> None:
    """Vérifie SCH-09 : avec `--wait`, l'horloge avance jusqu'à l'heure de reprise et
    la séquence B s'exécute réellement."""
    _seed_scheduled(full_env)

    result = runner.invoke(
        app, ["generate", SLUG, "--wait", "--runs-dir", str(full_env.runs_dir), "--json"]
    )

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["state"] == "completed"


def test_generate_llm_schedule_now_forces_immediate_execution(
    full_env: FullEnv, tmp_path: Path
) -> None:
    """Vérifie SCH-08 : `--llm-schedule now` force l'exécution immédiate même si
    l'heure de reprise n'est pas encore atteinte."""
    _seed_scheduled(full_env, hours_until_resume=48.0)

    result = runner.invoke(
        app,
        [
            "generate",
            SLUG,
            "--llm-schedule",
            "now",
            "--runs-dir",
            str(full_env.runs_dir),
            "--json",
        ],
    )

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["state"] == "completed"


def test_generate_rejects_an_unknown_llm_schedule_value(full_env: FullEnv) -> None:
    """Vérifie SCH-09 : une valeur de `--llm-schedule` hors `now`/`off-peak` est une
    erreur d'usage (code 2)."""
    _seed_scheduled(full_env)

    result = runner.invoke(
        app,
        ["generate", SLUG, "--llm-schedule", "whenever", "--runs-dir", str(full_env.runs_dir)],
    )

    assert result.exit_code == 2, result.output
