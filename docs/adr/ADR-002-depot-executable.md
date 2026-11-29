# ADR-002 — Dépôt exécutable, pas de bibliothèque publiée

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-28 |
| Référence | DEC-02 (`SPEC.md` §20) |
| Exigences liées | `GEN-06` |

## Contexte

Une bibliothèque Python publiée impose une API publique stable et ne résout pas les dépendances système (Tesseract).

## Décision

Le projet est un dépôt géré avec uv, exécuté par `uv run delonghi …` ou via une image Docker. Il n'est pas publié sur PyPI.

## Alternatives écartées

- Publication sur PyPI avec extras optionnels : coût de maintenance sans bénéfice pour les objectifs du projet.

## Conséquences

- Installation documentée en deux commandes, ou une image Docker.
- Liberté de faire évoluer les interfaces internes.
