# ADR-005 — Docling et Tesseract pour l'extraction

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-28 |
| Référence | DEC-05 (`SPEC.md` §20) |
| Exigences liées | `P5-01`, `P5-12`, `QA-08` |

## Contexte

L'extraction doit produire une structure riche (titres, tableaux, figures, notes, ordre de lecture), rester peu coûteuse et reproductible pour les tests.

## Décision

L'extraction utilise Docling avec Tesseract (langues `fra`, `eng`, `ara`) comme moteur OCR. DeepSeek-OCR sert de repli optionnel (désactivé par défaut, DEC-21).

## Alternatives écartées

- DeepSeek-OCR ou Gemini sur tout le document : qualité homogène, mais coût, lenteur et non-déterminisme.
- Marker, Unstructured, PyMuPDF : plus rapides ou plus simples, structure moins riche. Marker figure dans le benchmark OCR.

## Conséquences

- Coût quasi nul (CPU).
- Résultats déterministes, adaptés aux tests golden.
- Qualité limitée sur l'arabe scanné : compensée par la TDM visuelle et le repli optionnel.
