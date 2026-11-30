# ADR-026 — Port ImageProcessor

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-30 |
| Référence | DEC-26 (`SPEC.md` §20) |
| Exigences liées | `ARCH-34`, `ARCH-01`, `P2-02`, `P2-04` |

## Contexte

P2 produit des rendus WebP de la couverture (1200 et 300 px de haut) et applique des rectifications : recadrage, image téléversée. Ces opérations demandent une bibliothèque d'images (Pillow, ADR-025), que le noyau ne doit pas importer.

## Décision

Un port `ImageProcessor` (ARCH-34) expose les opérations d'image dont le noyau a besoin : dimensions, redimensionnement à une hauteur donnée avec encodage WebP, recadrage par fractions de la largeur et de la hauteur. L'adaptateur utilise Pillow ; un faux en mémoire l'accompagne (ARCH-30).

## Alternatives écartées

- Autoriser Pillow dans le noyau : plus simple, mais le noyau dépendrait d'une bibliothèque d'images et ses tests manipuleraient de vraies images.

## Conséquences

- Le noyau reste testable avec des octets factices ; seul l'adaptateur dépend de Pillow.
- Toute nouvelle opération d'image passe par ce port.
