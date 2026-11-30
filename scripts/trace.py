"""Traceability matrix: requirements of SPEC.md ↔ tickets ↔ tests (QA-02).

Sources:
- `SPEC.md`: requirement rows `| ID | … |` (decisions `DEC-*` and open points `OPEN-*`
  excluded); a row whose text is « *Supprimée en vX.Y.Z* » is a deleted requirement.
- `docs/tasks/T-*.md`: YAML header `id`, `status`, `requirements`.
- `tests/**/test_*.py`: docstring of each `test_*` function starting with « Vérifie »;
  the identifiers before the first « : » are the cited requirements.
- `scripts/trace_exemptions.txt`: requirements not testable by an automated test
  (one `ID : reason` per line).

Anomalies (reported, and `--check` exits 1):
- an identifier cited by a test or a ticket that is unknown or deleted;
- a requirement of a `done` ticket that no test cites (unless exempted);
- an active requirement attached to no ticket;
- with `--check`, a `docs/TRACEABILITY.md` that differs from the generated matrix.

Usage: `uv run python scripts/trace.py [--check] [--root DIR]`.
Without `--check`, writes `docs/TRACEABILITY.md`.
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ID = r"[A-Z][A-Z0-9]*(?:-[A-Z]+)*-[0-9]+"
_ROW = re.compile(rf"^\| ({ID}) \| (.*)$")
_ID = re.compile(rf"\b{ID}\b")
_EXCLUDED_PREFIXES = ("DEC-", "OPEN-")
_DELETED = re.compile(r"\*Supprimée en v[0-9.]+\.?\*")


@dataclass
class Ticket:
    id: str
    status: str
    requirements: list[str]


@dataclass
class Report:
    requirements: dict[str, bool]
    """Requirement id → deleted, in SPEC order."""
    tickets: dict[str, Ticket]
    citations: dict[str, list[str]]
    exemptions: dict[str, str]
    ticket_ids_by_requirement: dict[str, list[str]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        index: dict[str, list[str]] = defaultdict(list)
        for ticket in self.tickets.values():
            for requirement in ticket.requirements:
                index[requirement].append(ticket.id)
        self.ticket_ids_by_requirement = {k: sorted(v) for k, v in index.items()}

    def status(self, requirement: str) -> str:
        if self.requirements[requirement]:
            return "supprimée"
        if self.citations.get(requirement):
            return "testée"
        if requirement in self.exemptions:
            return "exemptée"
        return "à faire"

    def anomalies(self) -> list[str]:
        found: list[str] = []
        for requirement, sources in sorted(self.citations.items()):
            if requirement not in self.requirements:
                found.append(f"{requirement}: unknown requirement cited by {', '.join(sources)}")
            elif self.requirements[requirement]:
                found.append(f"{requirement}: deleted requirement cited by {', '.join(sources)}")
        for ticket in self.tickets.values():
            for requirement in ticket.requirements:
                if requirement not in self.requirements:
                    found.append(f"{requirement}: unknown requirement in {ticket.id}")
                elif self.requirements[requirement]:
                    found.append(f"{requirement}: deleted requirement in {ticket.id}")
                elif (
                    ticket.status == "done"
                    and not self.citations.get(requirement)
                    and requirement not in self.exemptions
                ):
                    found.append(f"{requirement}: no test, although {ticket.id} is done")
        for requirement, deleted in self.requirements.items():
            if not deleted and requirement not in self.ticket_ids_by_requirement:
                found.append(f"{requirement}: no ticket covers this requirement")
        for requirement in self.exemptions:
            if requirement not in self.requirements:
                found.append(f"{requirement}: unknown requirement in trace_exemptions.txt")
        return found


def parse_spec(text: str) -> dict[str, bool]:
    requirements: dict[str, bool] = {}
    for line in text.splitlines():
        match = _ROW.match(line)
        if match and not match.group(1).startswith(_EXCLUDED_PREFIXES):
            requirements.setdefault(match.group(1), bool(_DELETED.search(match.group(2))))
    return requirements


def parse_tickets(directory: Path) -> dict[str, Ticket]:
    tickets: dict[str, Ticket] = {}
    for path in sorted(directory.glob("T-*.md")):
        text = path.read_text(encoding="utf-8")
        if not text.startswith("---\n"):
            continue
        header = yaml.safe_load(text[4 : text.index("\n---", 4)]) or {}
        ticket_id = str(header.get("id", path.stem))
        tickets[ticket_id] = Ticket(
            id=ticket_id,
            status=str(header.get("status", "todo")),
            requirements=[str(r) for r in header.get("requirements") or []],
        )
    return tickets


def cited_ids(docstring: str) -> list[str]:
    """Identifiers cited by a test docstring: « Vérifie A, B : … »."""
    text = docstring.strip()
    if not text.startswith("Vérifie"):
        return []
    head = text[len("Vérifie") :].split(":", 1)[0]
    return _ID.findall(head)


def parse_tests(directory: Path) -> dict[str, list[str]]:
    citations: dict[str, list[str]] = defaultdict(list)
    for path in sorted(directory.rglob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        relative = path.relative_to(directory).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith(
                "test_"
            ):
                for requirement in cited_ids(ast.get_docstring(node) or ""):
                    citations[requirement].append(f"{relative}::{node.name}")
    return {key: sorted(set(value)) for key, value in citations.items()}


def parse_exemptions(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    exemptions: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            requirement, _, reason = line.partition(":")
            exemptions[requirement.strip()] = reason.strip()
    return exemptions


def build_report(root: Path) -> Report:
    return Report(
        requirements=parse_spec((root / "SPEC.md").read_text(encoding="utf-8")),
        tickets=parse_tickets(root / "docs" / "tasks"),
        citations=parse_tests(root / "tests"),
        exemptions=parse_exemptions(root / "scripts" / "trace_exemptions.txt"),
    )


def render_matrix(report: Report) -> str:
    lines = [
        "# Matrice de traçabilité",
        "",
        "> Fichier **généré** par `scripts/trace.py`. Ne pas modifier à la main.",
        "",
        "Colonnes : exigence de `SPEC.md`, tickets qui la couvrent, tests qui la citent dans leur docstring, statut.",
        "",
        "| Exigence | Tickets | Tests | Statut |",
        "|----------|---------|-------|--------|",
    ]
    for requirement, deleted in report.requirements.items():
        tickets = (
            "—"
            if deleted
            else ", ".join(report.ticket_ids_by_requirement.get(requirement, [])) or "—"
        )
        tests = ", ".join(report.citations.get(requirement, [])) or "—"
        lines.append(f"| {requirement} | {tickets} | {tests} | {report.status(requirement)} |")
    statuses = [report.status(r) for r in report.requirements]
    active = sum(s != "supprimée" for s in statuses)
    lines += [
        "",
        f"**{active} exigences actives** : {statuses.count('testée')} testées, "
        f"{statuses.count('exemptée')} exemptées, {statuses.count('à faire')} à faire.",
    ]
    anomalies = report.anomalies()
    if anomalies:
        lines += ["", "## Anomalies", "", *[f"- {a}" for a in anomalies]]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="Exit 1 on anomalies; do not write.")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    report = build_report(args.root)
    anomalies = report.anomalies()
    if args.check:
        for anomaly in anomalies:
            print(f"ANOMALY {anomaly}", file=sys.stderr)
        statuses = [report.status(r) for r in report.requirements]
        print(
            f"{statuses.count('testée')} tested, {statuses.count('exemptée')} exempted, "
            f"{statuses.count('à faire')} to do, {len(anomalies)} anomalies"
        )
        matrix = args.root / "docs" / "TRACEABILITY.md"
        stale = not matrix.is_file() or matrix.read_text(encoding="utf-8") != render_matrix(report)
        if stale:
            print("ANOMALY docs/TRACEABILITY.md is stale: run scripts/trace.py", file=sys.stderr)
        return 1 if anomalies or stale else 0
    (args.root / "docs" / "TRACEABILITY.md").write_text(render_matrix(report), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
