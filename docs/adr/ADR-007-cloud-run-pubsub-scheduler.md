# ADR-007 — Cloud Run, Pub/Sub et Cloud Scheduler

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-28 |
| Référence | DEC-07 (`SPEC.md` §20) |
| Exigences liées | `ARCH-40`, `ARCH-41`, `ARCH-44`, `INF-02`, `INF-05` |

## Contexte

Les ingestions durent de quelques minutes à plus d'une demi-heure. Le système doit passer à zéro sans usage.

## Décision

L'API FastAPI est un service Cloud Run (`min-instances = 0`). Le traitement est exécuté par des Cloud Run Jobs. Pub/Sub transporte les événements, Cloud Scheduler déclenche la reprise des étapes planifiées.

## Alternatives écartées

- Cloud Tasks : moins adapté aux tâches très longues.
- Cloud Workflows : orchestration déclarative, candidat V2.
- VM ou GKE : coût continu.
- Celery + Redis : Redis à héberger en permanence.

## Conséquences

- Pas de coût hors usage.
- Démarrage à froid de l'API (sans impact sur la démo statique, DEC-14).
