# ADR-008 — Table des matières en deux tours

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-28 |
| Référence | DEC-08 (`SPEC.md` §20) |
| Exigences liées | `P4-01`, `P6-01`, `P6-04`, `P6-05`, `UI-14` |

## Contexte

Une TDM fausse rend toute la segmentation et les résumés faux. Les numéros de page déclarés diffèrent souvent des pages PDF (pages liminaires, planches), et plusieurs systèmes de numérotation coexistent (romains, arabes, indiens).

## Décision

La TDM est lue en deux tours : un brouillon (signets, méthode visuelle ou textuelle) avant l'extraction du contenu, puis une vérification par recherche approximative des titres dans le contenu, calcul de segments de décalage et contrôle par les numéros imprimés. La correction humaine se fait sur un écran qui montre les images des pages de TDM.

## Alternatives écartées

- Un seul tour par LLM : plus simple, mais un décalage de pagination passe inaperçu.

## Conséquences

- Trois sources indépendantes croisées.
- Plus de code de vérification, entièrement déterministe et testable.
