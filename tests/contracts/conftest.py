"""Implementations under contract. GCP adapters are added here, run against the
Firestore emulator when `FIRESTORE_EMULATOR_HOST` is set (DATA-11); otherwise skipped,
like the other emulator-backed tests of `tests/integration/test_gcp_emulators.py`.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from delonghi.adapters.local.state_store import SqliteStateStore
from delonghi.adapters.local.storage import LocalStorage
from delonghi.adapters.local.usage_ledger import SqliteUsageLedger
from delonghi.core.ports import StateStore, Storage, UsageLedger
from tests.fakes import FakeStateStore, FakeStorage, FakeUsageLedger

FIRESTORE_EMULATOR = os.environ.get("FIRESTORE_EMULATOR_HOST")


@pytest.fixture(params=["fake", "local"])
def storage(request: pytest.FixtureRequest, tmp_path: Path) -> Storage:
    if request.param == "fake":
        return FakeStorage()
    return LocalStorage(tmp_path / "runs")


@pytest.fixture(
    params=[
        "fake",
        "sqlite-file",
        "sqlite-memory",
        pytest.param(
            "gcp-firestore",
            marks=pytest.mark.skipif(
                not FIRESTORE_EMULATOR, reason="FIRESTORE_EMULATOR_HOST not set"
            ),
        ),
    ]
)
def state_store(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[StateStore]:
    if request.param == "fake":
        yield FakeStateStore()
        return
    if request.param == "gcp-firestore":
        from google.cloud import firestore

        from delonghi.adapters.gcp.firestore_state import FirestoreStateStore

        yield FirestoreStateStore(firestore.Client())
        return
    target = tmp_path / "state.db" if request.param == "sqlite-file" else ":memory:"
    store = SqliteStateStore(target)
    yield store
    store.close()


@pytest.fixture(params=["fake", "sqlite-file", "sqlite-memory"])
def usage_ledger(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[UsageLedger]:
    if request.param == "fake":
        yield FakeUsageLedger()
        return
    target = tmp_path / "usage.db" if request.param == "sqlite-file" else ":memory:"
    ledger = SqliteUsageLedger(target)
    yield ledger
    ledger.close()
