# ADR-020 — Traitement simplifié des articles

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-28 |
| Référence | DEC-20 (`SPEC.md` §20) |
| Exigences liées | `P3-08`, `P3-09`, `P3-10`, `P8-09`, `P9-08` |

## Contexte

Les documents courts (articles, chapitres isolés) n'ont pas de TDM exploitable et ne justifient pas une hiérarchie de résumés.

## Décision

Un document de moins de 25 pages, ou sans signets ni page de TDM, est classé `article`. Pour un article, P4 et P6 sont ignorées, la structure est un nœud unique et un seul résumé est produit. Le type est modifiable pendant la revue.

## Alternatives écartées

- Traiter tous les documents comme des livres : appels inutiles et TDM vide systématique.

## Conséquences

- Moins de coût et de bruit pour les documents courts.
- Un livre sans TDM détectée est classé article : l'humain peut corriger à la revue.
