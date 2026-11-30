"""Golden files (QA-05) and reference corpus (QA-04).

- `golden.check(name, actual)` compares with `tests/golden/expected/{name}`;
  `--update-golden` rewrites the expected file (justify it in the pull request).
- `require_corpus(name)` returns the corpus PDF, or skips the test with an explicit
  message when the human has not provided it yet.
"""

from __future__ import annotations

import difflib
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parents[1]
GOLDEN_DIR = TESTS_DIR / "golden" / "expected"
CORPUS_DIR = TESTS_DIR / "corpus"


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("golden")
    group.addoption(
        "--update-golden",
        action="store_true",
        default=False,
        help="Rewrite the expected golden files instead of comparing (QA-05).",
    )
    group.addoption(
        "--golden-dir", default=str(GOLDEN_DIR), help="Directory of expected golden files."
    )


class Golden:
    def __init__(self, directory: Path, update: bool) -> None:
        self.directory = directory
        self.update = update

    def check(self, name: str, actual: str) -> None:
        path = self.directory / name
        if self.update:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(actual, encoding="utf-8")
            return
        if not path.is_file():
            pytest.fail(f"missing golden file {path}; run pytest with --update-golden to create it")
        expected = path.read_text(encoding="utf-8")
        if expected != actual:
            diff = "".join(
                difflib.unified_diff(
                    expected.splitlines(keepends=True),
                    actual.splitlines(keepends=True),
                    fromfile=f"expected/{name}",
                    tofile="actual",
                )
            )
            pytest.fail(
                f"golden mismatch for {name} (rerun with --update-golden if intended):\n{diff}"
            )


@pytest.fixture
def golden(request: pytest.FixtureRequest) -> Golden:
    config = request.config
    return Golden(Path(config.getoption("--golden-dir")), bool(config.getoption("--update-golden")))


def require_corpus(name: str, *, corpus_dir: Path = CORPUS_DIR) -> Path:
    path = corpus_dir / name
    if not path.is_file():
        pytest.skip(f"corpus file {name} is missing: see tests/corpus/README.md (QA-04)")
    return path
