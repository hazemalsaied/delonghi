---
paths:
  - "SPEC.md"
  - "docs/adr/**/*.md"
  - "docs/tasks/**/*.md"
---

# Règles de modification des documents de spécification

- `SPEC.md` ne se modifie que sur demande explicite de l'humain, via la procédure `/spec-change`.
- Toute modification de `SPEC.md` : incrément de version (§0.3), ligne dans l'historique (§22), identifiants supprimés marqués « *Supprimée en vX.Y.Z* » et jamais réutilisés.
- Une décision structurante nouvelle ou modifiée = un nouvel ADR (`docs/adr/ADR-NNN-titre.md`), et une ligne DEC dans `SPEC.md` §20. Un ADR accepté n'est pas réécrit : on le marque « Remplacé par ADR-NNN ».
- Un ticket ne change pas de périmètre en cours de route : si nécessaire, créer un nouveau ticket.
- Après toute modification de ces fichiers : `uv run python scripts/trace.py --check`.
