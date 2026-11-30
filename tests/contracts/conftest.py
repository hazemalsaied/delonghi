"""Implementations under contract. GCP adapters will be added here (emulators)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from delonghi.adapters.local.state_store import SqliteStateStore
from delonghi.adapters.local.storage import LocalStorage
from delonghi.adapters.local.usage_ledger import SqliteUsageLedger
from delonghi.core.ports import StateStore, Storage, UsageLedger
from tests.fakes import FakeStateStore, FakeStorage, FakeUsageLedger


@pytest.fixture(params=["fake", "local"])
def storage(request: pytest.FixtureRequest, tmp_path: Path) -> Storage:
    if request.param == "fake":
        return FakeStorage()
    return LocalStorage(tmp_path / "runs")


@pytest.fixture(params=["fake", "sqlite-file", "sqlite-memory"])
def state_store(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[StateStore]:
    if request.param == "fake":
        yield FakeStateStore()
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
