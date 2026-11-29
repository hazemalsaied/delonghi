# ADR-018 — Prompts gérés dans le dépôt

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-28 |
| Référence | DEC-18 (`SPEC.md` §20) |
| Exigences liées | `STEP-04`, `OBS-08` |

## Contexte

Langfuse propose une gestion de prompts. Le projet veut des prompts versionnés, relus en pull request et reproductibles dans les tests.

## Décision

Les prompts sont versionnés dans `prompts/` (`{étape}_{nom}.v{n}.md`). Langfuse reçoit uniquement leur nom et leur version en métadonnées.

## Alternatives écartées

- Gestion des prompts dans Langfuse : modification sans déploiement, mais perte de la traçabilité Git et tests moins déterministes.

## Conséquences

- Historique Git et revue de code des prompts.
- Toute modification de prompt passe par un commit et une nouvelle version.
