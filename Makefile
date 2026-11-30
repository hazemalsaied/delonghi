.PHONY: install format lint type test cov live trace check

install:
	uv sync

format:
	uv run ruff format .
	uv run ruff check --fix .

lint:
	uv run ruff format --check .
	uv run ruff check .

type:
	uv run mypy

test:
	uv run pytest

cov:
	uv run pytest --cov --cov-report=term-missing

live:
	uv run pytest -m live

trace:
	uv run python scripts/trace.py

check: lint type cov
