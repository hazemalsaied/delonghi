"""Tests du socle de la CLI et des commandes de consultation (§11, CLI-01 à CLI-05)."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from delonghi.adapters.local.state_store import SqliteStateStore
from delonghi.adapters.local.storage import LocalStorage
from delonghi.adapters.local.usage_ledger import SqliteUsageLedger
from delonghi.cli.main import app
from delonghi.core import paths
from delonghi.core.models import (
    Book,
    CallStatus,
    IngestionJob,
    JobMode,
    JobStep,
    LlmSchedule,
    PricingWindow,
    ReviewGate,
    Sequence,
    StepStatus,
    UsageRecord,
)
from delonghi.core.models.usage import UnitPrices

PDF_BYTES = b"%PDF-1.7\n% test document\n"
SHA = hashlib.sha256(PDF_BYTES).hexdigest()
SLUG = f"le-petit-prince-{SHA[:8]}"
T0 = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)
COMMANDS = ["status", "artifacts", "usage"]

runner = CliRunner()

_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _plain(output: str) -> str:
    """Strips ANSI codes: in CI (`GITHUB_ACTIONS`), Typer forces coloured Rich help
    rendering regardless of `terminal_width`, and a style change can land a code
    right inside an option name."""
    return _ANSI.sub("", output)


def _record(step: str, model: str, cost: float) -> UsageRecord:
    return UsageRecord(
        slug=SLUG,
        version=1,
        step=step,
        provider="deepseek",
        model=model,
        input_tokens=100,
        cached_input_tokens=0,
        output_tokens=10,
        pricing_window=PricingWindow.OFF_PEAK,
        unit_prices=UnitPrices(),
        cost_usd=cost,
        latency_ms=5,
        prompt_version="v1",
        status=CallStatus.OK,
        timestamp=T0,
    )


@pytest.fixture
def runs(tmp_path: Path) -> Path:
    """Un dossier `runs` avec un document, son job, deux artefacts et trois appels."""
    runs_dir = tmp_path / "runs"
    store = SqliteStateStore(runs_dir / "state.db")
    store.save_book(
        Book(slug=SLUG, sha256=SHA, original_filename="Le Petit Prince.pdf", owner_id="local")
    )
    store.save_job(
        IngestionJob(
            id="job-1",
            slug=SLUG,
            version=1,
            user_id="local",
            mode=JobMode.ONESHOT,
            llm_schedule=LlmSchedule.NOW,
            review_gate=ReviewGate.REQUIRED,
            status=StepStatus.DONE,
            sequence=Sequence.A,
            steps=[
                JobStep(step="P0", status=StepStatus.DONE),
                JobStep(step="P1", status=StepStatus.DONE),
            ],
            created_at=T0,
        )
    )
    store.close()
    storage = LocalStorage(runs_dir)
    storage.write(paths.step_file(SLUG, 1, "P0", "diagnosis.json"), b'{"pages": 96}')
    storage.write(paths.step_file(SLUG, 1, "P1", "pages.json"), b"[]")
    ledger = SqliteUsageLedger(runs_dir / "usage.db")
    ledger.record(_record("P1", "deepseek-v4-flash", 0.01))
    ledger.record(_record("P3", "deepseek-v4-flash", 0.02))
    ledger.record(_record("P9", "deepseek-v4-pro", 0.5))
    ledger.close()
    return runs_dir


def _invoke(*args: str) -> object:
    return runner.invoke(app, list(args), catch_exceptions=False)


# --- CLI-01, CLI-02 ------------------------------------------------------------------------------


def test_commands_are_registered() -> None:
    """Vérifie CLI-01 : la CLI Typer `delonghi` expose `status`, `artifacts`, `usage` et `schema`."""
    result = runner.invoke(app, ["--help"])
    output = _plain(result.output)
    for command in [*COMMANDS, "schema"]:
        assert command in output


@pytest.mark.parametrize("command", [*COMMANDS, "schema"])
def test_every_command_accepts_config_and_runs_dir(command: str) -> None:
    """Vérifie CLI-02 : toutes les commandes acceptent `--config PATH` et `--runs-dir PATH`."""
    result = runner.invoke(app, [command, "--help"], terminal_width=200)
    output = _plain(result.output)
    assert "--config" in output
    assert "--runs-dir" in output


def test_default_runs_dir_is_dot_runs(runs: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Vérifie CLI-02 : `--runs-dir` vaut `./runs` par défaut."""
    monkeypatch.chdir(runs.parent)
    result = runner.invoke(app, ["status", SLUG])
    assert result.exit_code == 0, result.output


def test_custom_config_file_is_loaded(runs: Path, tmp_path: Path) -> None:
    """Vérifie CLI-02 : `--config` charge un fichier YAML validé ; un fichier invalide est une erreur d'usage."""
    good = tmp_path / "good.yaml"
    good.write_text("review:\n  stale_after_days: 10\n", encoding="utf-8")
    bad = tmp_path / "bad.yaml"
    bad.write_text("unknown_key: 1\n", encoding="utf-8")

    assert (
        runner.invoke(
            app, ["status", SLUG, "--runs-dir", str(runs), "--config", str(good)]
        ).exit_code
        == 0
    )
    result = runner.invoke(app, ["status", SLUG, "--runs-dir", str(runs), "--config", str(bad)])
    assert result.exit_code == 2
    assert "unknown_key" in result.output


# --- CLI-03 -------------------------------------------------------------------------------------


def test_pdf_path_and_slug_designate_the_same_document(runs: Path, tmp_path: Path) -> None:
    """Vérifie CLI-03 : un chemin de PDF et un slug désignent le même document."""
    pdf = tmp_path / "copie quelconque.pdf"
    pdf.write_bytes(PDF_BYTES)

    by_slug = runner.invoke(app, ["status", SLUG, "--runs-dir", str(runs), "--json"])
    by_pdf = runner.invoke(app, ["status", str(pdf), "--runs-dir", str(runs), "--json"])

    assert by_slug.exit_code == by_pdf.exit_code == 0
    assert json.loads(by_slug.output) == json.loads(by_pdf.output)
    assert json.loads(by_slug.output)["slug"] == SLUG


def test_unknown_document_is_a_usage_error(runs: Path, tmp_path: Path) -> None:
    """Vérifie CLI-03, CLI-04 : un slug ou un PDF inconnus donnent le code 2."""
    other = tmp_path / "autre.pdf"
    other.write_bytes(b"%PDF other")

    assert (
        runner.invoke(app, ["status", "absent-doc-00000000", "--runs-dir", str(runs)]).exit_code
        == 2
    )
    assert runner.invoke(app, ["status", str(other), "--runs-dir", str(runs)]).exit_code == 2
    assert (
        runner.invoke(
            app, ["status", str(tmp_path / "missing.pdf"), "--runs-dir", str(runs)]
        ).exit_code
        == 2
    )


# --- CLI-04 -------------------------------------------------------------------------------------


def test_exit_code_success_is_zero(runs: Path) -> None:
    """Vérifie CLI-04 : succès, code 0."""
    assert runner.invoke(app, ["status", SLUG, "--runs-dir", str(runs)]).exit_code == 0


def test_exit_code_usage_error_is_two(runs: Path) -> None:
    """Vérifie CLI-04 : erreur d'usage (option inconnue, argument manquant), code 2."""
    assert runner.invoke(app, ["status", SLUG, "--no-such-option"]).exit_code == 2
    assert runner.invoke(app, ["status"]).exit_code == 2


def test_exit_code_runtime_error_is_one(runs: Path) -> None:
    """Vérifie CLI-04 : erreur d'exécution (base d'état illisible), code 1."""
    (runs / "state.db").write_bytes(b"this is not sqlite")

    result = runner.invoke(app, ["status", SLUG, "--runs-dir", str(runs)])

    assert result.exit_code == 1


@pytest.mark.parametrize("pending", [StepStatus.REVIEW, StepStatus.SCHEDULED])
def test_exit_code_three_when_steps_wait(runs: Path, pending: StepStatus) -> None:
    """Vérifie CLI-04 : code 3 si des étapes restent au statut `review` ou `scheduled`."""
    store = SqliteStateStore(runs / "state.db")
    job = store.get_job("job-1")
    assert job is not None
    job.steps.append(JobStep(step="P8", status=pending))
    store.save_job(job)
    store.close()

    assert runner.invoke(app, ["status", SLUG, "--runs-dir", str(runs)]).exit_code == 3


def test_missing_runs_dir_is_a_usage_error_without_side_effect(tmp_path: Path) -> None:
    """Vérifie CLI-04, GEN-10 : un `--runs-dir` absent donne le code 2 et ne crée aucune base."""
    missing = tmp_path / "nowhere"

    result = runner.invoke(app, ["status", "foo-doc-00000000", "--runs-dir", str(missing)])

    assert result.exit_code == 2
    assert not missing.exists()


def test_open_with_json_is_refused(runs: Path) -> None:
    """Vérifie CLI-05 : `--open` (contenu brut) ne se combine pas avec `--json`."""
    result = runner.invoke(
        app, ["artifacts", SLUG, "--runs-dir", str(runs), "--step", "P0", "--open", "--json"]
    )
    assert result.exit_code == 2


# --- CLI-05 : consultation ------------------------------------------------------------------------


def test_status_json(runs: Path) -> None:
    """Vérifie CLI-05 : `status --json` donne le statut de chaque étape."""
    result = runner.invoke(app, ["status", SLUG, "--runs-dir", str(runs), "--json"])

    data = json.loads(result.output)
    assert data["state"] == "analysis_pending"
    assert data["version"] == 1
    assert [(s["step"], s["status"]) for s in data["steps"]] == [("P0", "done"), ("P1", "done")]


def test_status_text_output(runs: Path) -> None:
    """Vérifie CLI-05 : sans `--json`, une sortie lisible."""
    result = runner.invoke(app, ["status", SLUG, "--runs-dir", str(runs)])
    assert SLUG in result.output
    assert "P0" in result.output and "done" in result.output


def test_artifacts_json_lists_step_status_file_size_date(runs: Path) -> None:
    """Vérifie CLI-05 : `artifacts DOC --json` liste étape, statut, fichier, taille et date."""
    result = runner.invoke(app, ["artifacts", SLUG, "--runs-dir", str(runs), "--json"])

    assert result.exit_code == 0, result.output
    rows = json.loads(result.output)
    assert [(r["step"], r["status"], r["file"], r["size"]) for r in rows] == [
        ("P0", "done", "00_ingest/diagnosis.json", 13),
        ("P1", "done", "01_preanalysis/pages.json", 2),
    ]
    assert all(datetime.fromisoformat(r["date"]).tzinfo is not None for r in rows)


def test_artifacts_filter_by_step_and_open(runs: Path) -> None:
    """Vérifie CLI-05 : `--step` filtre, `--open` affiche le contenu, `--version` choisit la version."""
    filtered = runner.invoke(
        app, ["artifacts", SLUG, "--runs-dir", str(runs), "--step", "P1", "--json"]
    )
    assert [r["file"] for r in json.loads(filtered.output)] == ["01_preanalysis/pages.json"]

    opened = runner.invoke(
        app, ["artifacts", SLUG, "--runs-dir", str(runs), "--step", "P0", "--open"]
    )
    assert '{"pages": 96}' in opened.output

    empty = runner.invoke(
        app, ["artifacts", SLUG, "--runs-dir", str(runs), "--version", "2", "--json"]
    )
    assert json.loads(empty.output) == []

    assert runner.invoke(app, ["artifacts", SLUG, "--runs-dir", str(runs), "--open"]).exit_code == 2
    assert (
        runner.invoke(app, ["artifacts", SLUG, "--runs-dir", str(runs), "--step", "P99"]).exit_code
        == 2
    )


def test_usage_by_model(runs: Path) -> None:
    """Vérifie CLI-05, USE-05 : `usage DOC --by model` agrège le registre."""
    result = runner.invoke(app, ["usage", SLUG, "--runs-dir", str(runs), "--by", "model", "--json"])

    data = json.loads(result.output)
    assert data["deepseek/deepseek-v4-flash"]["calls"] == 2
    assert data["deepseek/deepseek-v4-flash"]["cost_usd"] == pytest.approx(0.03)
    assert data["deepseek/deepseek-v4-pro"]["cost_usd"] == pytest.approx(0.5)


def test_usage_by_step_is_default_and_has_text_output(runs: Path) -> None:
    """Vérifie CLI-05 : `usage` agrège par étape par défaut ; la sortie texte montre le total."""
    as_json = runner.invoke(app, ["usage", SLUG, "--runs-dir", str(runs), "--json"])
    assert set(json.loads(as_json.output)) == {"P1", "P3", "P9"}

    as_text = runner.invoke(app, ["usage", SLUG, "--runs-dir", str(runs)])
    assert "total" in as_text.output.lower() and "0.53" in as_text.output


def test_usage_rejects_unknown_dimension(runs: Path) -> None:
    """Vérifie CLI-04 : une dimension inconnue est une erreur d'usage."""
    assert (
        runner.invoke(app, ["usage", SLUG, "--runs-dir", str(runs), "--by", "color"]).exit_code == 2
    )


# --- schema ---------------------------------------------------------------------------------------


def test_schema_writes_the_three_json_schemas(tmp_path: Path) -> None:
    """Vérifie DATA-02, CFG-03 : `delonghi schema --out DIR` génère les trois JSON Schema."""
    out = tmp_path / "schemas"

    result = runner.invoke(app, ["schema", "--out", str(out)])

    assert result.exit_code == 0, result.output
    assert sorted(p.name for p in out.iterdir()) == [
        "book.schema.json",
        "chunk.schema.json",
        "config.schema.json",
    ]
    repo = Path(__file__).resolve().parents[3] / "schemas" / "v1" / "book.schema.json"
    assert (out / "book.schema.json").read_text(encoding="utf-8") == repo.read_text(
        encoding="utf-8"
    )
