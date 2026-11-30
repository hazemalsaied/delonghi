"""Tests du script de traçabilité `scripts/trace.py` (QA-02)."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts import trace

SPEC = """# Spec

| ID | Exigence |
|----|----------|
| GEN-01 | Première exigence. |
| GEN-02 | *Supprimée en v1.1.0.* |
| NFR-ML-03 | Exigence à identifiant composé. |
| P6-04 | Exigence d'étape. |
| QA-01 | Règle de travail. |

| ID | Décision | Statut |
|----|----------|--------|
| DEC-01 | Une décision | Acceptée |

| ID | Point ouvert | Défaut |
|----|--------------|--------|
| OPEN-01 | Un point | x |
"""


def _project(tmp_path: Path, *, test_body: str, ticket_status: str = "done") -> Path:
    (tmp_path / "SPEC.md").write_text(SPEC, encoding="utf-8")
    tasks = tmp_path / "docs" / "tasks"
    tasks.mkdir(parents=True)
    (tasks / "T-001.md").write_text(
        f"---\nid: T-001\nstatus: {ticket_status}\nrequirements: [GEN-01, NFR-ML-03, QA-01]\n---\n# T-001\n",
        encoding="utf-8",
    )
    (tasks / "T-002.md").write_text(
        "---\nid: T-002\nstatus: todo\nrequirements: [P6-04]\n---\n# T-002\n", encoding="utf-8"
    )
    tests = tmp_path / "tests" / "unit"
    tests.mkdir(parents=True)
    (tests / "test_sample.py").write_text(test_body, encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "trace_exemptions.txt").write_text(
        "# identifiant : raison\nQA-01 : règle de travail, vérifiée par la revue\n",
        encoding="utf-8",
    )
    return tmp_path


GOOD_TESTS = '''
def test_one():
    """Vérifie GEN-01, NFR-ML-03 : deux exigences."""

def test_two():
    """Vérifie P6-04 : une exigence d'étape."""

def helper():
    """Vérifie GEN-99 : pas un test, ignoré."""
'''


def test_requirements_are_extracted_from_spec_tables() -> None:
    """Vérifie QA-02 : les identifiants d'exigences sont lus dans les tableaux de `SPEC.md`, hors décisions et points ouverts."""
    requirements = trace.parse_spec(SPEC)

    assert list(requirements) == ["GEN-01", "GEN-02", "NFR-ML-03", "P6-04", "QA-01"]
    assert requirements["GEN-02"] is True  # supprimée
    assert requirements["GEN-01"] is False


def test_ticket_headers_and_test_docstrings_are_parsed(tmp_path: Path) -> None:
    """Vérifie QA-02 : les en-têtes de tickets et les docstrings `Vérifie …` des fonctions de test sont lus."""
    root = _project(tmp_path, test_body=GOOD_TESTS)

    tickets = trace.parse_tickets(root / "docs" / "tasks")
    citations = trace.parse_tests(root / "tests")

    assert tickets["T-001"].status == "done"
    assert tickets["T-001"].requirements == ["GEN-01", "NFR-ML-03", "QA-01"]
    assert citations["GEN-01"] == ["unit/test_sample.py::test_one"]
    assert citations["P6-04"] == ["unit/test_sample.py::test_two"]
    assert "GEN-99" not in citations


def test_clean_project_has_no_anomaly(tmp_path: Path) -> None:
    """Vérifie QA-02 : un projet cohérent ne présente aucune anomalie ; `--check` renvoie 0."""
    root = _project(tmp_path, test_body=GOOD_TESTS)

    report = trace.build_report(root)

    assert report.anomalies() == []
    assert trace.main(["--root", str(root)]) == 0
    assert trace.main(["--root", str(root), "--check"]) == 0


def test_unknown_and_deleted_ids_are_reported(tmp_path: Path) -> None:
    """Vérifie QA-02 : un identifiant inconnu ou supprimé cité dans un test est une anomalie."""
    body = (
        GOOD_TESTS
        + '''
def test_typo():
    """Vérifie GEN-77, GEN-02 : coquille et exigence supprimée."""
'''
    )
    root = _project(tmp_path, test_body=body)

    anomalies = trace.build_report(root).anomalies()

    assert any("GEN-77" in a and "unknown" in a for a in anomalies)
    assert any("GEN-02" in a and "deleted" in a for a in anomalies)
    assert trace.main(["--root", str(root), "--check"]) == 1


def test_done_ticket_requirement_without_test_is_reported(tmp_path: Path) -> None:
    """Vérifie QA-02 : une exigence d'un ticket `done` sans test est une anomalie, sauf exemption motivée."""
    body = '''
def test_two():
    """Vérifie P6-04 : une exigence d'étape."""
'''
    root = _project(tmp_path, test_body=body)

    anomalies = trace.build_report(root).anomalies()

    assert any("GEN-01" in a and "T-001" in a for a in anomalies)
    assert not any("QA-01" in a for a in anomalies)  # exemptée
    assert trace.main(["--root", str(root), "--check"]) == 1


def test_todo_ticket_without_test_is_not_an_anomaly(tmp_path: Path) -> None:
    """Vérifie QA-02 : seules les exigences des tickets terminés doivent déjà être testées."""
    root = _project(tmp_path, test_body="def test_x():\n    pass\n", ticket_status="todo")
    assert trace.build_report(root).anomalies() == []


def test_requirement_without_ticket_is_reported(tmp_path: Path) -> None:
    """Vérifie QA-02 : une exigence active rattachée à aucun ticket est signalée."""
    root = _project(tmp_path, test_body=GOOD_TESTS)
    (root / "SPEC.md").write_text(
        SPEC.replace("| QA-01 |", "| QA-02 | Orpheline. |\n| QA-01 |"), encoding="utf-8"
    )

    assert any("QA-02" in a and "no ticket" in a for a in trace.build_report(root).anomalies())


def test_matrix_format_is_stable(tmp_path: Path) -> None:
    """Vérifie QA-02 : la matrice garde le format de `docs/TRACEABILITY.md` et se régénère à l'identique."""
    root = _project(tmp_path, test_body=GOOD_TESTS)

    first = trace.render_matrix(trace.build_report(root))
    second = trace.render_matrix(trace.build_report(root))

    assert first == second
    assert "| Exigence | Tickets | Tests | Statut |" in first
    assert "| GEN-01 | T-001 | unit/test_sample.py::test_one | testée |" in first
    assert "| GEN-02 | — | — | supprimée |" in first
    assert "| QA-01 | T-001 | — | exemptée |" in first


def test_check_reports_a_stale_matrix(tmp_path: Path) -> None:
    """Vérifie QA-02 : `--check` échoue si `docs/TRACEABILITY.md` n'est pas à jour."""
    root = _project(tmp_path, test_body=GOOD_TESTS)
    trace.main(["--root", str(root)])
    (root / "docs" / "TRACEABILITY.md").write_text("old\n", encoding="utf-8")

    assert trace.main(["--root", str(root), "--check"]) == 1


def test_main_writes_matrix(tmp_path: Path) -> None:
    """Vérifie QA-02 : sans `--check`, le script écrit `docs/TRACEABILITY.md`."""
    root = _project(tmp_path, test_body=GOOD_TESTS)

    assert trace.main(["--root", str(root)]) == 0
    assert (
        (root / "docs" / "TRACEABILITY.md")
        .read_text(encoding="utf-8")
        .startswith("# Matrice de traçabilité")
    )


def test_repository_is_traceable() -> None:
    """Vérifie QA-02 : le dépôt lui-même ne présente aucune anomalie de traçabilité."""
    root = Path(__file__).resolve().parents[2]
    anomalies = trace.build_report(root).anomalies()
    assert anomalies == [], "\n".join(anomalies)


@pytest.mark.parametrize(
    ("docstring", "expected"),
    [
        ("Vérifie GEN-01 : x", ["GEN-01"]),
        ("Vérifie GEN-01, P6-04, NFR-ML-03 : x", ["GEN-01", "P6-04", "NFR-ML-03"]),
        ("Vérifie STEP-08 : réessayée 3 fois (USE-07)", ["STEP-08"]),
        ("Une docstring sans exigence.", []),
    ],
)
def test_ids_are_read_before_the_colon(docstring: str, expected: list[str]) -> None:
    """Vérifie QA-02 : seuls les identifiants placés avant les deux-points sont des citations."""
    assert trace.cited_ids(docstring) == expected
