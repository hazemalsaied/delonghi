"""Local wiring and error handling shared by CLI commands (CLI-02, CLI-04, GEN-10).

Layout of `--runs-dir` (default `./runs`): artifacts under `{slug}/…` (§6.2), state in
`state.db`, usage ledger in `usage.db`.

Exit codes (CLI-04): 0 success, 1 runtime error, 2 usage error (Typer/Click, invalid
configuration, unknown document), 3 steps left `review` or `scheduled`.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import wraps
from pathlib import Path
from typing import Annotated, Any

import typer

from delonghi.adapters.local.state_store import SqliteStateStore
from delonghi.adapters.local.storage import LocalStorage
from delonghi.adapters.local.usage_ledger import SqliteUsageLedger
from delonghi.core.config import PipelineConfig, load_config, load_config_files
from delonghi.core.errors import ConfigError, DelonghiError

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_PENDING = 3

STATE_DB = "state.db"
USAGE_DB = "usage.db"

ConfigOption = Annotated[
    Path | None,
    typer.Option("--config", help="Pipeline configuration file (YAML).", dir_okay=False),
]
RunsDirOption = Annotated[
    Path,
    typer.Option("--runs-dir", help="Directory holding the runs, state and usage ledger."),
]
JsonOption = Annotated[bool, typer.Option("--json", help="Structured output.")]
DEFAULT_RUNS_DIR = Path("runs")


@dataclass
class LocalContext:
    config: PipelineConfig
    runs_dir: Path
    storage: LocalStorage
    store: SqliteStateStore
    ledger: SqliteUsageLedger


def load_cli_config(path: Path | None) -> PipelineConfig:
    """Configuration from `--config` on top of the defaults; errors are usage errors (exit 2)."""
    try:
        return load_config_files(path) if path is not None else load_config()
    except ConfigError as exc:
        raise typer.BadParameter(str(exc), param_hint="--config") from exc


@contextmanager
def local_context(runs_dir: Path, config_path: Path | None) -> Iterator[LocalContext]:
    config = load_cli_config(config_path)
    if not runs_dir.is_dir():  # consultation must not create an empty state
        raise typer.BadParameter(
            f"runs directory {runs_dir} does not exist", param_hint="--runs-dir"
        )
    store = SqliteStateStore(runs_dir / STATE_DB)
    ledger = SqliteUsageLedger(runs_dir / USAGE_DB)
    try:
        yield LocalContext(config, runs_dir, LocalStorage(runs_dir), store, ledger)
    finally:
        store.close()
        ledger.close()


def cli_errors[**P, R](command: Callable[P, R]) -> Callable[P, R]:
    """Map business and storage errors to exit code 1; usage errors (`typer.BadParameter`) keep code 2."""

    @wraps(command)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return command(*args, **kwargs)
        except (typer.TyperException, typer.Exit):
            raise
        except ConfigError as exc:
            raise typer.BadParameter(str(exc)) from exc
        except (DelonghiError, sqlite3.DatabaseError, OSError) as exc:
            code = getattr(exc, "code", type(exc).__name__)
            typer.echo(f"Error [{code}]: {exc}", err=True)
            raise typer.Exit(EXIT_ERROR) from exc

    return wrapper


def echo_json(data: Any) -> None:
    import json

    typer.echo(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=False))
