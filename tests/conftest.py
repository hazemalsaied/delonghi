"""Configuration commune des tests."""

from __future__ import annotations

import logging
from collections.abc import Iterator

import pytest

pytest_plugins = ["pytester", "tests.plugins.network_guard", "tests.plugins.golden"]


@pytest.fixture(autouse=True)
def restore_root_logging() -> Iterator[None]:
    """Rend au logger racine ses handlers et son niveau après chaque test (NFR-40).

    `configure_logging` installe un puits sur le logger racine, c'est-à-dire un état
    global du processus : tout test qui l'appelle — directement, ou en invoquant la CLI
    par `CliRunner`, dont le callback le configure — laisserait sinon derrière lui un
    handler pointant sur un flux que Click a capturé puis abandonné, et un niveau abaissé.
    Les tests suivants verraient alors des lignes disparaître ou s'ajouter selon l'ordre
    d'exécution, ce qu'interdit `.claude/rules/tests.md`.
    """
    handlers = list(logging.root.handlers)
    level = logging.root.level
    try:
        yield
    finally:
        logging.root.handlers[:] = handlers
        logging.root.setLevel(level)
