# ADR-025 — Images avec Pillow, OCR par le binaire Tesseract

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-30 |
| Référence | DEC-25 (`SPEC.md` §20) |
| Exigences liées | `ARCH-24`, `P1-05`, `P1-07`, `P2-02`, `P2-04` |

## Contexte

P1-07 et P2-02 demandent des rendus WebP (vignettes de 300 px de large, couverture en 1200 et 300 px de haut), et P2-04 un recadrage de couverture. Aucune bibliothèque d'images n'était prévue. L'OCR Tesseract (P1-05) passe par le port `OcrEngine` ; sa liaison C (`tesserocr`) doit être compilée contre libtesseract, ce qui est difficile sur le poste de développement (macOS 12).

## Décision

- Pillow est la bibliothèque d'images des adaptateurs : encodage PNG et WebP, redimensionnement, recadrage. Elle remplace l'encodeur PNG écrit à la main de l'adaptateur PDF. Le noyau ne l'importe pas : il manipule des octets d'image et des dimensions.
- L'adaptateur `OcrEngine` appelle le binaire `tesseract` en sous-processus (sortie TSV avec confiance par mot), sans liaison Python. Le binaire et les langues `fra`, `eng`, `ara` sont installés par Homebrew en local et par le gestionnaire de paquets dans l'image Docker.

## Alternatives écartées

- `tesserocr` : plus rapide (pas de processus par page), mais compilation fragile ; à reconsidérer si le coût du sous-processus devient gênant sur P5.
- Vignettes PNG sans Pillow : changerait la spec (WebP) pour économiser une dépendance largement utilisée.

## Conséquences

- Une dépendance de plus (`pillow`), avec paquets précompilés pour les plateformes visées.
- Un processus `tesseract` par page traitée : acceptable pour l'OCR basse résolution des pages liminaires ; à mesurer sur P5.
- Les tests unitaires de l'adaptateur OCR utilisent un faux binaire ; le test `live` exige `tesseract` installé.

**Précision (T-024, ADR-027)** : P5-01 n'utilise finalement pas le port `OcrEngine`. Docling pilote lui-même l'OCR multi-zones par page via `TesseractCliOcrOptions`, qui appelle le même binaire `tesseract` en sous-processus ; `OcrEngine` reste réservé à l'OCR image par image de P1. Voir ADR-005 et ADR-027.
