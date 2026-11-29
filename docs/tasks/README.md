# Tickets

Un ticket = une unité de travail de quelques heures = une branche = une pull request.

## En-tête (YAML)

| Champ | Valeurs |
|-------|---------|
| `id` | `T-NNN` |
| `status` | `todo`, `in_progress`, `done`, `blocked` |
| `phase` | 0 à 5 (voir `docs/plan/ROADMAP.md`) |
| `estimate_hours` | Estimation |
| `depends_on` | Tickets à terminer avant |
| `requirements` | Identifiants d'exigences de `SPEC.md` |
| `adr` | ADR liés |

## Sections

Objectif · Exigences couvertes · Décisions liées · Fichiers concernés · **Tests à écrire d'abord** · Notes d'implémentation · Hors périmètre · Définition de « terminé ».

## Règles

- Un ticket ne change pas de périmètre en cours de route : créer un nouveau ticket.
- Un seul ticket `in_progress` à la fois.
- Nouveau ticket : numéro suivant, même structure, ajout dans `docs/plan/ROADMAP.md`.
