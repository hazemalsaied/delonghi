"""Tests des journaux structurés (NFR-40).

NFR-40 : « Les journaux DOIVENT être structurés en JSON et contenir `slug`,
`version`, `job_id` et `step` quand ils sont applicables. »

Le module visé est `delonghi.core.logging`, qui ne masque pas le `logging` de la
bibliothèque standard : ces tests importent les deux côte à côte, `logging` pour
émettre et inspecter la racine, `delonghi.core.logging` pour le contrat testé.

Trois choses sont vérifiées ici :

- le formateur rend une ligne JSON par enregistrement, trace d'exception comprise ;
- `log_context` lie les quatre champs, s'imbrique et se restaure ;
- les champs arrivent réellement d'une exécution d'étape (`Orchestrator.run_step`)
  et la configuration est bien posée aux points d'entrée — sans quoi le module
  serait une bibliothèque que personne n'appelle.
"""

from __future__ import annotations

import io
import json
import logging
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from delonghi.core.config import load_config
from delonghi.core.container import build_ports
from delonghi.core.logging import JsonFormatter, configure_logging, log_context
from delonghi.core.models import (
    IngestionJob,
    JobMode,
    JobStep,
    LlmSchedule,
    ReviewGate,
    Sequence,
    StepStatus,
)
from delonghi.core.orchestrator import Orchestrator
from delonghi.core.steps import StepContext, StepResult
from tests.fakes import FakeClock, fake_registry

SLUG = "doc-a-0000000a"
CONTEXT_KEYS = ("slug", "version", "job_id", "step")

ENTRY_POINTS = (
    "src/delonghi/worker/analysis.py",
    "src/delonghi/worker/generation.py",
    "src/delonghi/worker/resume.py",
    "src/delonghi/api/main.py",
    # La CLI est un point d'entrée comme les autres : sans elle, les enregistrements du
    # noyau émis pendant un `uv run delonghi …` tombent sur `logging.lastResort`, en
    # texte libre — or c'est là qu'on reproduit une panne vue en production.
    "src/delonghi/cli/main.py",
)

REPO_ROOT = Path(__file__).resolve().parents[2]


# --- outillage de capture ---------------------------------------------------------------------


@pytest.fixture
def root_logging() -> Iterator[None]:
    """Sauve et restaure les handlers et le niveau du logger racine.

    Sans cela, un test qui installe un handler (ou appelle `configure_logging`)
    priverait les suivants de la capture de pytest.
    """
    handlers = list(logging.root.handlers)
    level = logging.root.level
    try:
        yield
    finally:
        logging.root.handlers[:] = handlers
        logging.root.setLevel(level)


class Capture:
    """Un handler sur la racine, muni du `JsonFormatter`, dont on relit les lignes."""

    def __init__(self) -> None:
        self.stream = io.StringIO()
        self.handler = logging.StreamHandler(self.stream)
        self.handler.setFormatter(JsonFormatter())

    @property
    def lines(self) -> list[str]:
        self.handler.flush()
        return [line for line in self.stream.getvalue().split("\n") if line.strip()]

    @property
    def records(self) -> list[dict[str, Any]]:
        return [json.loads(line) for line in self.lines]

    def one(self) -> dict[str, Any]:
        records = self.records
        assert len(records) == 1, records
        return records[0]


@pytest.fixture
def capture(root_logging: None) -> Iterator[Capture]:
    sink = Capture()
    logging.root.handlers.append(sink.handler)
    logging.root.setLevel(logging.DEBUG)
    try:
        yield sink
    finally:
        logging.root.removeHandler(sink.handler)


# --- une ligne est du JSON, et ne porte que les champs applicables -----------------------------


def test_line_outside_any_context_is_json_without_contextual_keys(capture: Capture) -> None:
    """Vérifie NFR-40 : hors contexte, la ligne est du JSON valide portant message et sévérité,
    sans aucune des quatre clés — « quand ils sont applicables » interdit un `step` à `null`."""
    logging.getLogger("delonghi.test").warning("nothing bound here")

    record = capture.one()

    assert record["message"] == "nothing bound here"
    assert record["severity"] == "WARNING"
    assert record["logger"] == "delonghi.test"
    assert [key for key in CONTEXT_KEYS if key in record] == []


def test_bound_context_puts_the_four_fields_on_the_line(capture: Capture) -> None:
    """Vérifie NFR-40 : une ligne émise dans `log_context` porte `slug`, `version`, `job_id` et `step`."""
    with log_context(slug=SLUG, version=2, job_id="job-a", step="P5"):
        logging.getLogger("delonghi.test").info("extracting pages")

    record = capture.one()

    assert record["message"] == "extracting pages"
    assert record["slug"] == SLUG
    assert str(record["version"]) == "2"
    assert record["job_id"] == "job-a"
    assert record["step"] == "P5"


def test_nested_contexts_add_without_losing_and_pop_on_exit(capture: Capture) -> None:
    """Vérifie NFR-40 : l'imbrication ajoute sans perdre, et la sortie du contexte intérieur
    retire `step` tout en gardant `job_id`."""
    logger = logging.getLogger("delonghi.test")
    with log_context(job_id="job-a"):
        logger.info("outer")
        with log_context(step="P6"):
            logger.info("inner")
        logger.info("after inner")

    outer, inner, after = capture.records

    assert (outer["job_id"], "step" in outer) == ("job-a", False)
    assert (inner["job_id"], inner["step"]) == ("job-a", "P6")
    assert (after["job_id"], "step" in after) == ("job-a", False)


def test_exception_inside_a_context_propagates_and_restores_it(capture: Capture) -> None:
    """Vérifie NFR-40 : une exception traverse `log_context`, qui restaure quand même le contexte."""
    logger = logging.getLogger("delonghi.test")

    with pytest.raises(ValueError, match="boom"), log_context(job_id="job-a", step="P5"):
        raise ValueError("boom")

    logger.info("back outside")

    record = capture.one()
    assert [key for key in CONTEXT_KEYS if key in record] == []


def test_logged_exception_trace_stays_in_one_json_line(capture: Capture) -> None:
    """Vérifie NFR-40 : la trace d'une exception journalisée va dans un champ du JSON et non
    sur plusieurs lignes — une ligne de journal multi-lignes casse l'ingestion."""
    logger = logging.getLogger("delonghi.test")

    with log_context(slug=SLUG, step="P5"):
        try:
            raise ValueError("boom in P5")
        except ValueError:
            logger.exception("step failed")

    assert len(capture.lines) == 1
    record = capture.one()
    assert record["message"] == "step failed"
    assert record["severity"] == "ERROR"
    assert record["slug"] == SLUG
    trace = "".join(
        str(value) for key, value in record.items() if key not in {"message", "severity", "logger"}
    )
    assert "ValueError" in trace
    assert "boom in P5" in trace


# --- configuration ----------------------------------------------------------------------------


def test_configure_logging_is_idempotent(root_logging: None, capsys: Any) -> None:
    """Vérifie NFR-40 : `configure_logging` appelé deux fois n'installe qu'un handler vers
    stdout, donc n'émet pas deux fois la même ligne."""
    configure_logging()
    configure_logging()

    logging.getLogger("delonghi.test").info("only once")
    for handler in logging.root.handlers:
        handler.flush()
    lines = [
        line for line in capsys.readouterr().out.split("\n") if "only once" in line and line.strip()
    ]

    assert len(lines) == 1
    assert json.loads(lines[0])["message"] == "only once"


def test_configure_logging_honours_its_level(root_logging: None, capsys: Any) -> None:
    """Vérifie NFR-40 : le niveau demandé est appliqué au logger racine, et le formateur
    installé est bien le formateur JSON."""
    configure_logging(level=logging.DEBUG)

    logging.getLogger("delonghi.test").debug("verbose")
    for handler in logging.root.handlers:
        handler.flush()

    assert logging.root.level == logging.DEBUG
    assert any(isinstance(h.formatter, JsonFormatter) for h in logging.root.handlers)
    assert any(
        json.loads(line)["message"] == "verbose"
        for line in capsys.readouterr().out.split("\n")
        if line.strip()
    )


# --- les champs viennent réellement de l'exécution d'une étape ---------------------------------


@dataclass
class LoggingStep:
    """Une étape qui journalise : c'est elle qui prouve que l'orchestrateur lie le contexte."""

    id: str = "P0"
    name: str = "ingest"
    depends_on: tuple[str, ...] = ()

    def run(self, ctx: StepContext) -> StepResult:
        logging.getLogger("delonghi.test.step").info("running %s", self.id)
        return StepResult()


def _job(job_id: str = "job-a", slug: str = SLUG) -> IngestionJob:
    return IngestionJob(
        id=job_id,
        slug=slug,
        version=3,
        user_id="u1",
        mode=JobMode.BATCH,
        llm_schedule=LlmSchedule.NOW,
        review_gate=ReviewGate.REQUIRED,
        status=StepStatus.PENDING,
        sequence=Sequence.A,
        steps=[JobStep(step="P0")],
        created_at=FakeClock().now(),
    )


def test_step_execution_logs_carry_slug_version_job_id_and_step(capture: Capture) -> None:
    """Vérifie NFR-40 : une ligne émise pendant l'exécution d'une étape par l'orchestrateur
    porte `slug`, `version`, `job_id` et `step`, sans que l'étape ait à les passer."""
    ports = build_ports(load_config(), fake_registry())
    ports.state_store.save_job(_job())
    orchestrator = Orchestrator(
        ports=ports,
        config=load_config(),
        steps=[LoggingStep()],  # type: ignore[list-item]
    )

    orchestrator.run_step("job-a", "P0")

    emitted = [r for r in capture.records if r.get("message") == "running P0"]
    assert len(emitted) == 1, capture.records
    record = emitted[0]
    assert record["slug"] == SLUG
    assert str(record["version"]) == "3"
    assert record["job_id"] == "job-a"
    assert record["step"] == "P0"


def test_logs_outside_a_step_do_not_keep_the_step_context(capture: Capture) -> None:
    """Vérifie NFR-40 : le contexte d'étape est retiré à la fin de l'étape, donc une ligne
    émise après l'orchestrateur ne porte plus `step`."""
    ports = build_ports(load_config(), fake_registry())
    ports.state_store.save_job(_job())
    orchestrator = Orchestrator(
        ports=ports,
        config=load_config(),
        steps=[LoggingStep()],  # type: ignore[list-item]
    )
    orchestrator.run_step("job-a", "P0")

    logging.getLogger("delonghi.test").info("done with the job")

    [record] = [r for r in capture.records if r.get("message") == "done with the job"]
    assert [key for key in CONTEXT_KEYS if key in record] == []


# --- la configuration est posée aux points d'entrée --------------------------------------------


@pytest.mark.parametrize("relative", ENTRY_POINTS)
def test_entry_points_configure_structured_logging(relative: str) -> None:
    """Vérifie NFR-40 : les points d'entrée des workers et de l'API installent la journalisation
    structurée via `configure_logging` et n'appellent pas `logging.basicConfig`, qui produirait
    des lignes en texte libre."""
    source = (REPO_ROOT / relative).read_text(encoding="utf-8")

    assert "basicConfig" not in source, f"{relative} still uses logging.basicConfig (NFR-40)"
    assert "configure_logging" in source, f"{relative} never calls configure_logging (NFR-40)"
    assert "from delonghi.core.logging import" in source, relative


def test_core_logging_module_does_not_shadow_the_standard_library() -> None:
    """Vérifie NFR-40 : `delonghi.core.logging` est un module du noyau distinct du `logging`
    de la bibliothèque standard, qui reste utilisable tel quel."""
    import delonghi.core.logging as core_logging

    assert core_logging is not logging
    assert core_logging.__name__ == "delonghi.core.logging"
    assert sys.modules["logging"] is logging


# --- les lignes émises hors d'une étape portent aussi ce qu'elles connaissent ---------------------


def test_the_worker_loop_binds_the_job_of_a_failed_document(capture: Capture) -> None:
    """Vérifie NFR-40 : la ligne d'échec d'un document d'un lot — celle qu'on cherchera —
    porte `job_id` en champ, et non interpolé dans son message.

    `run_each` isole chaque document pour que l'échec de l'un n'abandonne pas les autres
    (STEP-07) : son `except` est donc le seul endroit où cet échec est journalisé, et il
    est hors de toute étape."""
    from delonghi.worker.context import run_each

    def explode(job_id: str) -> object:
        raise RuntimeError("no such job")

    failures = run_each(["job-b"], "analysis", explode)

    assert failures == 1
    [record] = [r for r in capture.records if r["severity"] == "ERROR"]
    assert record["job_id"] == "job-b"
    assert "RuntimeError" in str(record["stack_trace"])


def test_the_pubsub_trigger_binds_the_document_and_the_job() -> None:
    """Vérifie NFR-40 : les lignes du déclencheur Pub/Sub portent `slug` et `job_id`.

    Un événement ignoré — job purgé, livraison déjà traitée — est précisément ce qu'on
    vient chercher dans les journaux quand une ingestion n'a pas démarré ; avec les
    identifiants dans le texte du message, la recherche par `job_id` ne les trouve pas."""
    source = (REPO_ROOT / "src/delonghi/api/routes/internal.py").read_text(encoding="utf-8")

    assert "from delonghi.core.logging import log_context" in source
    assert "log_context(slug=envelope.slug)" in source, (
        "the trigger must bind the document it acts on (NFR-40)"
    )
    assert "log_context(job_id=job_id)" in source, (
        "the trigger must bind the job it launches (NFR-40)"
    )
