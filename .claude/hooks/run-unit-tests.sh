#!/usr/bin/env bash
# En fin de tour, lance les tests unitaires si du Python a changé.
# Code 2 : Claude reçoit l'échec et doit corriger avant de s'arrêter.
INPUT=$(cat)
ACTIVE=$(printf '%s' "$INPUT" | jq -r '.stop_hook_active // false')
[ "$ACTIVE" = "true" ] && exit 0          # évite les boucles
cd "$CLAUDE_PROJECT_DIR" || exit 0
[ -f pyproject.toml ] || exit 0
[ -d tests/unit ] || exit 0
command -v uv >/dev/null 2>&1 || exit 0
git status --porcelain 2>/dev/null | grep -qE '\.py$' || exit 0
OUT=$(uv run --quiet pytest tests/unit -q -x -m "not live" 2>&1)
if [ $? -ne 0 ]; then
  printf 'Les tests unitaires échouent. Corrige-les avant de terminer :\n%s\n' "$(printf '%s' "$OUT" | tail -40)" >&2
  exit 2
fi
exit 0
