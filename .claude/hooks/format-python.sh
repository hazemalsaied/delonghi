#!/usr/bin/env bash
# Formate et corrige automatiquement un fichier Python après modification (QA-07).
INPUT=$(cat)
FILE_PATH=$(printf '%s' "$INPUT" | jq -r '.tool_input.file_path // empty')
case "$FILE_PATH" in *.py) ;; *) exit 0 ;; esac
cd "$CLAUDE_PROJECT_DIR" || exit 0
[ -f pyproject.toml ] || exit 0
command -v uv >/dev/null 2>&1 || exit 0
uv run --quiet ruff format "$FILE_PATH" >/dev/null 2>&1
uv run --quiet ruff check --fix --quiet "$FILE_PATH" >/dev/null 2>&1
exit 0
