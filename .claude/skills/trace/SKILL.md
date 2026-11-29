---
name: trace
description: Régénère la matrice de traçabilité exigences ↔ tickets ↔ tests et signale les exigences non couvertes.
disable-model-invocation: true
allowed-tools: Bash(uv run python scripts/trace.py *) Read
---

1. Lance `uv run python scripts/trace.py --check`.
2. Lis `docs/TRACEABILITY.md`.
3. Résume :
   - le nombre d'exigences couvertes par un ticket et par au moins un test ;
   - les exigences de tickets `done` **sans test** (anomalie à corriger en priorité) ;
   - les identifiants cités dans les tests ou tickets qui **n'existent pas** dans `SPEC.md` (coquille ou exigence supprimée) ;
   - les exigences sans ticket.
4. Propose les actions correctives, sans les appliquer.
