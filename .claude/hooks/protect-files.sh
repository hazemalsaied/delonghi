#!/usr/bin/env bash
# Bloque l'écriture dans les fichiers sensibles (CFG-06) et dans .git.
INPUT=$(cat)
FILE_PATH=$(printf '%s' "$INPUT" | jq -r '.tool_input.file_path // empty')
[ -z "$FILE_PATH" ] && exit 0
case "$FILE_PATH" in
  */.env|*/.env.*|.env|.env.*)
    case "$FILE_PATH" in *.env.example) exit 0 ;; esac
    echo "Écriture refusée : $FILE_PATH contient des secrets (CFG-06). Modifie .env.example à la place." >&2
    exit 2 ;;
  */.git/*|.git/*)
    echo "Écriture refusée dans .git/." >&2
    exit 2 ;;
esac
exit 0
