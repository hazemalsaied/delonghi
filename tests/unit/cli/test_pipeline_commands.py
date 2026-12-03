"""Tests des commandes CLI qui exécutent le pipeline : `analyze`, `batch`, `step`,
`review`, `validate`, `toc --edit`, `run` (SEQ-04, SEQ-07, SEQ-10).

Les 9 étapes réelles (P0 à P8) sont remplacées par des étapes factices triviales : ce
ticket porte sur la CLI (arguments, codes de sortie, droits, résilience du batch), pas
sur la logique métier de chaque étape, déjà testée par son propre ticket.
"""

from __future__ import annotations

import functools
import json
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from typer.testing import CliRunner

from delonghi.cli.main import app
from delonghi.cli.pipeline import pipeline_context
from delonghi.cli.resolve import latest_job
from delonghi.core.container import AdapterRegistry
from delonghi.core.models import Role, StepStatus, User
from delonghi.core.steps.base import StepContext, StepResult
from tests.fakes import (
    FakeClock,
    FakeEventPublisher,
    FakeExtractor,
    FakeImageProcessor,
    FakeLLMProvider,
    FakeMetadataSource,
    FakeOcrEngine,
    FakePdfReader,
    FakeTracer,
    FakeVisionProvider,
)

runner = CliRunner()

PDF_BYTES = b"%PDF-1.7 fake content for the CLI tests"

_DEPENDS_ON = {
    "P0": (),
    "P1": ("P0",),
    "P2": ("P1",),
    "P3": ("P1",),
    "P4": ("P1", "P3"),
    "P5": ("P0",),
    "P6": ("P4", "P5"),
    "P7": ("P5", "P6"),
    "P8": ("P7",),
    "P9": ("P3", "P5", "P7", "P8"),
    "P10": ("P3", "P6", "P9"),
    "P11": ("P3", "P6", "P9", "P10"),
    "P12": ("P5", "P7", "P8"),
    "P13": ("P3", "P5", "P6", "P7", "P9", "P10", "P11", "P12"),
}


@dataclass
class _FakeStep:
    id: str
    name: str
    depends_on: tuple[str, ...]
    log: list[str]
    fail: bool = False

    def run(self, ctx: StepContext) -> StepResult:
        self.log.append(self.id)
        if self.fail:
            raise RuntimeError(f"{self.id} failed")
        return StepResult()


def _fake_steps(log: list[str], *, failing: str | None = None) -> list[_FakeStep]:
    return [
        _FakeStep(sid, sid.lower(), deps, log, fail=(sid == failing))
        for sid, deps in _DEPENDS_ON.items()
    ]


def _recorder(ctx):  # type: ignore[no-untyped-def]
    assert ctx.recorder is not None
    return ctx.recorder


def _model(ctx):  # type: ignore[no-untyped-def]
    assert ctx.model is not None
    return ctx.model.model


def _fake_registry_factory(storage, store, ledger) -> AdapterRegistry:  # type: ignore[no-untyped-def]
    registry = AdapterRegistry()
    registry.register("storage", "local", lambda ctx: storage)
    registry.register("state_store", "sqlite", lambda ctx: store)
    registry.register("usage_ledger", "sqlite", lambda ctx: ledger)
    registry.register("clock", "system", lambda ctx: FakeClock())
    registry.register("event_publisher", "log", lambda ctx: FakeEventPublisher())
    registry.register("ocr_engine", "tesseract", lambda ctx: FakeOcrEngine())
    registry.register("tracer", "noop", lambda ctx: FakeTracer())
    registry.register("tracer", "langfuse", lambda ctx: FakeTracer())
    registry.register(
        "metadata_source", "openlibrary", lambda ctx: FakeMetadataSource(name="openlibrary")
    )
    registry.register(
        "llm",
        "deepseek",
        lambda ctx: FakeLLMProvider(_recorder(ctx), provider="deepseek", model=_model(ctx)),
    )
    registry.register(
        "vision",
        "vertex",
        lambda ctx: FakeVisionProvider(_recorder(ctx), provider="vertex", model=_model(ctx)),
    )
    registry.register("pdf_reader", "pypdfium2", lambda ctx: FakePdfReader())
    registry.register("image_processor", "pillow", lambda ctx: FakeImageProcessor())
    registry.register("extractor", "docling", lambda ctx: FakeExtractor())
    return registry


@dataclass
class _Env:
    runs_dir: Path
    log: list[str] = field(default_factory=list)


def _patch(
    monkeypatch: pytest.MonkeyPatch,
    env: _Env,
    *,
    failing: str | None = None,
    pricing_path: Path | None = None,
) -> None:
    patched = functools.partial(
        pipeline_context,
        registry_factory=_fake_registry_factory,
        steps=_fake_steps(env.log, failing=failing),
        **({} if pricing_path is None else {"pricing_path": pricing_path}),
    )
    for module in ("analyze", "batch", "step", "validate", "toc", "run"):
        monkeypatch.setattr(f"delonghi.cli.commands.{module}.pipeline_context", patched)


_ALWAYS_PEAK_PRICING = """\
version: 1
effective_from: 2026-01-01
windows:
  deepseek:
    peak:
      - { days: [mon, tue, wed, thu, fri, sat, sun], start: "00:00", end: "23:59" }
  vertex:
    peak: []
models:
  deepseek/deepseek-v4-flash:
    verified: true
    peak:     { input: 1.0, cached_input: 0.25, output: 4.0 }
    off_peak: { input: 0.5, cached_input: 0.125, output: 2.0 }
  deepseek/deepseek-v4-pro:
    verified: true
    peak:     { input: 2.0, cached_input: 0.5, output: 8.0 }
    off_peak: { input: 1.0, cached_input: 0.25, output: 4.0 }
  vertex/deepseek-v4.1-flash-maas:
    verified: true
    flat: { input: 0.3, output: 1.2 }
"""


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Env:
    e = _Env(runs_dir=tmp_path / "runs")
    _patch(monkeypatch, e)
    return e


def _pdf(tmp_path: Path, name: str = "book.pdf") -> Path:
    path = tmp_path / name
    # Distinct content per file: ingest_pdf rejects two documents with the same sha256
    # for the same owner (duplicate detection), unrelated to what these tests cover.
    path.write_bytes(PDF_BYTES + name.encode())
    return path


# --- analyze ----------------------------------------------------------------------------------


def test_analyze_runs_sequence_a_and_ends_at_awaiting_validation(env: _Env, tmp_path: Path) -> None:
    """Vérifie SEQ-01, SEQ-02 : `delonghi analyze PDF` exécute P0 à P8 et termine à
    `awaiting_validation` (code de sortie 3)."""
    result = runner.invoke(
        app, ["analyze", str(_pdf(tmp_path)), "--runs-dir", str(env.runs_dir), "--json"]
    )

    assert result.exit_code == 3, result.output
    data = json.loads(result.output)
    assert data["state"] == "awaiting_validation"
    assert env.log == [f"P{i}" for i in range(9)]


# --- batch (SEQ-10) -----------------------------------------------------------------------------


def test_batch_runs_every_pdf_and_one_failure_does_not_stop_the_rest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vérifie SEQ-10 : `delonghi batch DIR` exécute la séquence A sur chaque PDF ; un
    échec n'arrête pas les autres."""
    env = _Env(runs_dir=tmp_path / "runs")
    _patch(monkeypatch, env, failing="P3")
    pdf_dir = tmp_path / "pdfs"
    pdf_dir.mkdir()
    _pdf(pdf_dir, "a.pdf")
    _pdf(pdf_dir, "b.pdf")

    result = runner.invoke(app, ["batch", str(pdf_dir), "--runs-dir", str(env.runs_dir), "--json"])

    data = json.loads(result.output)
    assert len(data["results"]) == 2
    # Both fail at P3 independently (Orchestrator turns the exception into a `failed`
    # outcome rather than propagating it); neither crash affects the other's result.
    assert all(r["state"] == "failed" for r in data["results"])
    assert result.exit_code == 1


# --- review -------------------------------------------------------------------------------------


def test_review_shows_toc_alerts_and_plan(env: _Env, tmp_path: Path) -> None:
    """Vérifie que `delonghi review DOC` affiche l'état, la TDM et les alertes d'un
    document (même vides, les étapes factices ne produisant rien)."""
    analyze = runner.invoke(
        app, ["analyze", str(_pdf(tmp_path)), "--runs-dir", str(env.runs_dir), "--json"]
    )
    slug = json.loads(analyze.output)["slug"]

    result = runner.invoke(app, ["review", slug, "--runs-dir", str(env.runs_dir), "--json"])

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["slug"] == slug
    assert data["state"] == "awaiting_validation"
    assert data["toc"] == []


# --- validate (SEQ-04, SEQ-07, SEQ-10) -----------------------------------------------------------


def test_validate_refuses_a_non_owner_non_admin_user(env: _Env, tmp_path: Path) -> None:
    """Vérifie SEQ-04 : `delonghi validate` refuse si l'utilisateur n'est ni
    propriétaire ni admin."""
    analyze = runner.invoke(
        app, ["analyze", str(_pdf(tmp_path)), "--runs-dir", str(env.runs_dir), "--json"]
    )
    slug = json.loads(analyze.output)["slug"]

    result = runner.invoke(
        app, ["validate", slug, "--by", "someone-else", "--runs-dir", str(env.runs_dir)]
    )

    assert result.exit_code == 2, result.output


def test_validate_accepts_the_owner_and_multiple_documents(env: _Env, tmp_path: Path) -> None:
    """Vérifie SEQ-04, SEQ-10 : le propriétaire peut valider, et plusieurs documents en
    une seule commande (validation groupée)."""
    slugs = []
    for name in ("a.pdf", "b.pdf"):
        analyze = runner.invoke(
            app, ["analyze", str(_pdf(tmp_path, name)), "--runs-dir", str(env.runs_dir), "--json"]
        )
        slugs.append(json.loads(analyze.output)["slug"])

    result = runner.invoke(app, ["validate", *slugs, "--runs-dir", str(env.runs_dir), "--json"])

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert len(data["results"]) == 2
    assert all(r["state"] == "completed" for r in data["results"])


def test_validate_generate_runs_sequence_b_despite_an_off_peak_job(
    env: _Env, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vérifie SEQ-07 et SCH-03 : pendant les heures pleines DeepSeek, sans
    `--generate`, un job planifié aux heures creuses (`batch`) reste
    `generation_scheduled` après validation ; `--generate` déclenche la séquence
    B tout de suite malgré cela."""
    pricing_path = tmp_path / "always_peak_pricing.yaml"
    pricing_path.write_text(_ALWAYS_PEAK_PRICING, encoding="utf-8")
    _patch(monkeypatch, env, pricing_path=pricing_path)

    pdf_dir = tmp_path / "pdfs"
    pdf_dir.mkdir()
    _pdf(pdf_dir, "a.pdf")
    _pdf(pdf_dir, "b.pdf")
    batch_result = runner.invoke(
        app, ["batch", str(pdf_dir), "--runs-dir", str(env.runs_dir), "--json"]
    )
    slugs = [r["slug"] for r in json.loads(batch_result.output)["results"]]
    assert all(
        r["state"] == "awaiting_validation" for r in json.loads(batch_result.output)["results"]
    )

    not_generated = runner.invoke(
        app, ["validate", slugs[0], "--runs-dir", str(env.runs_dir), "--json"]
    )
    assert json.loads(not_generated.output)["results"][0]["state"] == "generation_scheduled"

    generated = runner.invoke(
        app, ["validate", slugs[1], "--generate", "--runs-dir", str(env.runs_dir), "--json"]
    )
    assert generated.exit_code == 0, generated.output
    assert json.loads(generated.output)["results"][0]["state"] == "completed"


def test_validate_accepts_an_admin_who_is_not_the_owner(env: _Env, tmp_path: Path) -> None:
    """Vérifie SEQ-04 : un `admin` peut valider même sans être le propriétaire."""
    analyze = runner.invoke(
        app, ["analyze", str(_pdf(tmp_path)), "--runs-dir", str(env.runs_dir), "--json"]
    )
    slug = json.loads(analyze.output)["slug"]
    with pipeline_context(
        env.runs_dir, None, registry_factory=_fake_registry_factory, steps=[]
    ) as pc:
        pc.ports.state_store.save_user(
            User(
                id="admin-1",
                email="a@x.test",
                display_name="Admin",
                role=Role.ADMIN,
                created_at=pc.ports.clock.now(),
            )
        )

    result = runner.invoke(
        app, ["validate", slug, "--by", "admin-1", "--runs-dir", str(env.runs_dir), "--json"]
    )

    assert result.exit_code == 0, result.output


# --- toc --edit (SEQ-06) --------------------------------------------------------------------------


def test_toc_edit_revalidates_and_reruns_p7_p8(
    env: _Env, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vérifie SEQ-06 : `delonghi toc DOC --edit` ouvre `$EDITOR` et, une fois modifiée,
    relance P7 et P8 avec la TDM revalidée."""
    analyze = runner.invoke(
        app, ["analyze", str(_pdf(tmp_path)), "--runs-dir", str(env.runs_dir), "--json"]
    )
    slug = json.loads(analyze.output)["slug"]
    env.log.clear()
    edited_toc = json.dumps(
        [
            {
                "id": "t1",
                "title": "Chapitre 1",
                "level": 1,
                "source": "manual",
                "status": "verified",
            }
        ]
    )
    monkeypatch.setattr("delonghi.cli.commands.toc.click.edit", lambda text, extension: edited_toc)

    result = runner.invoke(app, ["toc", slug, "--edit", "--runs-dir", str(env.runs_dir), "--json"])

    assert result.exit_code == 0, result.output
    assert env.log == ["P7", "P8"]
    data = json.loads(result.output)
    assert [e["title"] for e in data["toc"]] == ["Chapitre 1"]


def test_toc_edit_cancelled_or_unchanged_does_not_revalidate(
    env: _Env, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vérifie SEQ-06 : si l'édition est annulée (`$EDITOR` ferme sans sauvegarder,
    `click.edit` renvoie `None`) ou laisse le texte inchangé, P7 et P8 ne sont pas
    relancés."""
    analyze = runner.invoke(
        app, ["analyze", str(_pdf(tmp_path)), "--runs-dir", str(env.runs_dir), "--json"]
    )
    slug = json.loads(analyze.output)["slug"]
    env.log.clear()
    monkeypatch.setattr("delonghi.cli.commands.toc.click.edit", lambda text, extension: None)

    result = runner.invoke(app, ["toc", slug, "--edit", "--runs-dir", str(env.runs_dir), "--json"])

    assert result.exit_code == 0, result.output
    assert env.log == []
    assert json.loads(result.output)["toc"] == []


# --- step, run ------------------------------------------------------------------------------------


def test_step_runs_a_single_step(env: _Env, tmp_path: Path) -> None:
    """Vérifie que `delonghi step P3 DOC` exécute uniquement l'étape demandée."""
    analyze = runner.invoke(
        app, ["analyze", str(_pdf(tmp_path)), "--runs-dir", str(env.runs_dir), "--json"]
    )
    slug = json.loads(analyze.output)["slug"]
    env.log.clear()

    result = runner.invoke(app, ["step", "P3", slug, "--runs-dir", str(env.runs_dir), "--json"])

    assert result.exit_code == 0, result.output
    assert env.log == ["P3"]
    assert json.loads(result.output)["status"] == StepStatus.DONE.value


def test_run_resumes_from_a_given_step(env: _Env, tmp_path: Path) -> None:
    """Vérifie que `delonghi run DOC --from P5` relance à partir de l'étape donnée."""
    analyze = runner.invoke(
        app, ["analyze", str(_pdf(tmp_path)), "--runs-dir", str(env.runs_dir), "--json"]
    )
    slug = json.loads(analyze.output)["slug"]
    env.log.clear()

    result = runner.invoke(
        app, ["run", slug, "--from", "P5", "--runs-dir", str(env.runs_dir), "--json"]
    )

    # The document stays `awaiting_validation` (set by the prior `analyze`, untouched
    # by a direct `--from` re-run, which does not transition sequence state) -> pending.
    assert result.exit_code == 3, result.output
    assert env.log == ["P5", "P6", "P7", "P8"]


def test_run_stops_after_the_to_step(env: _Env, tmp_path: Path) -> None:
    """Vérifie que `delonghi run DOC --from P5 --to P6` s'arrête après l'étape donnée."""
    analyze = runner.invoke(
        app, ["analyze", str(_pdf(tmp_path)), "--runs-dir", str(env.runs_dir), "--json"]
    )
    slug = json.loads(analyze.output)["slug"]
    env.log.clear()

    result = runner.invoke(
        app,
        ["run", slug, "--from", "P5", "--to", "P6", "--runs-dir", str(env.runs_dir), "--json"],
    )

    assert result.exit_code == 3, result.output
    assert env.log == ["P5", "P6"]


# --- SCH-08, SCH-09 : `--llm-schedule`/`--wait` sur `run`/`batch` --------------------------------


def test_run_llm_schedule_updates_the_existing_job(env: _Env, tmp_path: Path) -> None:
    """Vérifie SCH-08 : `delonghi run DOC --llm-schedule off-peak` met à jour
    `job.llm_schedule` du job existant avant de relancer."""
    analyze = runner.invoke(
        app, ["analyze", str(_pdf(tmp_path)), "--runs-dir", str(env.runs_dir), "--json"]
    )
    slug = json.loads(analyze.output)["slug"]
    env.log.clear()

    result = runner.invoke(
        app,
        [
            "run",
            slug,
            "--from",
            "P5",
            "--llm-schedule",
            "off-peak",
            "--runs-dir",
            str(env.runs_dir),
            "--json",
        ],
    )

    assert result.exit_code == 3, result.output
    with pipeline_context(
        env.runs_dir, None, registry_factory=_fake_registry_factory, steps=[]
    ) as pc:
        job = latest_job(pc.ports.state_store, slug)
    assert job is not None
    assert job.llm_schedule.value == "off_peak"


def test_run_rejects_an_unknown_llm_schedule_value(env: _Env, tmp_path: Path) -> None:
    """Vérifie SCH-09 : une valeur de `--llm-schedule` hors `now`/`off-peak` est une
    erreur d'usage (code 2) pour `run`."""
    analyze = runner.invoke(
        app, ["analyze", str(_pdf(tmp_path)), "--runs-dir", str(env.runs_dir), "--json"]
    )
    slug = json.loads(analyze.output)["slug"]

    result = runner.invoke(
        app, ["run", slug, "--llm-schedule", "whenever", "--runs-dir", str(env.runs_dir)]
    )

    assert result.exit_code == 2, result.output


def test_run_accepts_wait_without_effect_on_sequence_a(env: _Env, tmp_path: Path) -> None:
    """Vérifie SCH-09 : `run` accepte `--wait` syntaxiquement (conformité CLI), sans
    effet réel sur la séquence A (hors périmètre de ce ticket, limitation documentée)."""
    analyze = runner.invoke(
        app, ["analyze", str(_pdf(tmp_path)), "--runs-dir", str(env.runs_dir), "--json"]
    )
    slug = json.loads(analyze.output)["slug"]
    env.log.clear()

    result = runner.invoke(
        app,
        ["run", slug, "--from", "P5", "--wait", "--runs-dir", str(env.runs_dir), "--json"],
    )

    assert result.exit_code == 3, result.output
    assert env.log == ["P5", "P6", "P7", "P8"]


def test_batch_llm_schedule_overrides_the_default_for_new_jobs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vérifie SCH-07, SCH-08 : `delonghi batch DIR --llm-schedule now` force `now`
    pour chaque job créé, malgré le défaut `off_peak` des jobs Batch."""
    env = _Env(runs_dir=tmp_path / "runs")
    _patch(monkeypatch, env)
    pdf_dir = tmp_path / "pdfs"
    pdf_dir.mkdir()
    _pdf(pdf_dir, "a.pdf")

    result = runner.invoke(
        app,
        ["batch", str(pdf_dir), "--llm-schedule", "now", "--runs-dir", str(env.runs_dir), "--json"],
    )

    assert result.exit_code == 3, result.output
    slug = json.loads(result.output)["results"][0]["slug"]
    with pipeline_context(
        env.runs_dir, None, registry_factory=_fake_registry_factory, steps=[]
    ) as pc:
        job = latest_job(pc.ports.state_store, slug)
    assert job is not None
    assert job.llm_schedule.value == "now"


def test_batch_rejects_an_unknown_llm_schedule_value(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vérifie SCH-09 : une valeur de `--llm-schedule` hors `now`/`off-peak` est une
    erreur d'usage (code 2) pour `batch`."""
    env = _Env(runs_dir=tmp_path / "runs")
    _patch(monkeypatch, env)
    pdf_dir = tmp_path / "pdfs"
    pdf_dir.mkdir()
    _pdf(pdf_dir, "a.pdf")

    result = runner.invoke(
        app, ["batch", str(pdf_dir), "--llm-schedule", "whenever", "--runs-dir", str(env.runs_dir)]
    )

    assert result.exit_code == 2, result.output
