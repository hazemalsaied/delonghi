"""Fixtures locales aux tests des points d'entrée worker."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

WORKER_ENV = (
    "CLOUD_RUN_TASK_INDEX",
    "CLOUD_RUN_TASK_COUNT",
    "DELONGHI_JOB_IDS",
    "DELONGHI_BATCH_ID",
)


@pytest.fixture(autouse=True)
def clean_worker_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Aucune variable Cloud Run / Delonghi héritée de l'environnement de la machine :
    les tests de partitionnement (ARCH-42) ne doivent pas dépendre de l'extérieur."""
    for name in WORKER_ENV:
        monkeypatch.delenv(name, raising=False)
    yield
