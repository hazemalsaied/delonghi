# ADR-027 — Port Extractor, OCR de P5 piloté par Docling

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-12-01 |
| Référence | DEC-27 (`SPEC.md` §20) |
| Exigences liées | `ARCH-35`, `P5-01`, `P5-02`, `P5-03`, `P5-07`, `P5-10` |

## Contexte

P5 extrait le contenu structuré du PDF (blocs typés, page, boîte englobante) avec Docling, Tesseract comme moteur OCR (DEC-05, ADR-005). Le noyau ne doit pas importer Docling ; il lui faut donc un port dédié.

Se posait aussi la question du chemin de l'OCR : ADR-025 indiquait que l'OCR Tesseract de P5-01 passerait par le port `OcrEngine` (ARCH-24), comme celui de P1. En pratique, Docling pilote lui-même, page par page, quelles zones OCRiser et combine le résultat avec sa propre analyse de mise en page ; `OcrEngine` est conçu pour reconnaître le texte d'une image isolée (une page ou une vignette), pas pour cette orchestration interne multi-zones. Un moteur OCR Docling personnalisé qui délèguerait chaque zone à `OcrEngine` est possible (Docling expose un point d'extension `OcrOptions`/`BaseOcrModel`), mais demande de sous-classer une API interne non stabilisée de Docling, pour un bénéfice limité puisque le binaire appelé reste `tesseract` dans les deux cas.

## Décision

- Un port `Extractor` (ARCH-35) expose `extract(pdf, mode, languages) -> list[ExtractedPage]` : une page par page du document, avec ses blocs (type, niveau pour un titre, texte, page, boîte englobante) et le moteur/la confiance retenus pour la page (P5-03, P5-07, P5-10). L'adaptateur local est `DoclingExtractor`.
- Docling pilote lui-même l'invocation du binaire `tesseract`, via `TesseractCliOcrOptions` (toujours en sous-processus, sans liaison C — cohérent avec DEC-25/ADR-025). Il ne passe pas par le port `OcrEngine`, qui reste réservé à l'OCR image par image de P1 (P1-05). ADR-025 est précisée en conséquence : sa mention de P5-01 est retirée.
- Le mode OCR (`auto`, `force`, `off`, P5-02) se traduit en options Docling (`OcrMode.DEFAULT`/`FULL_PAGE`, `do_ocr=False`).
- La structuration des tableaux, la classification d'images et les enrichissements code/formule sont désactivés : hors périmètre tant que les notes, images, tableaux et figures ne sont pas traités (T-025). *Mise à jour T-025 : la structuration des tableaux (`do_table_structure`) est activée ; la classification d'images et les enrichissements code/formule restent désactivés (toujours hors périmètre).*

## Alternatives écartées

- Moteur OCR Docling personnalisé délégant à `OcrEngine` : respecterait ADR-025 à la lettre, mais s'appuie sur une API interne de Docling non garantie stable, pour le même binaire `tesseract` au final.
- Laisser le noyau importer Docling directement : violerait ARCH-20 à ARCH-29 (le noyau ne parle qu'aux ports) et rendrait les tests du noyau dépendants de Docling.

## Complément

*Mise à jour T-054 : la signature du port gagne une plage de pages facultative pour le
découpage d'ARCH-43. Voir [ADR-033](ADR-033-extraction-par-tranches-de-pages.md), qui
étend la première décision ci-dessus sans la remplacer.*

## Conséquences

- Le noyau reste sans import de Docling ; seul l'adaptateur `DoclingExtractor` en dépend.
- Deux chemins d'OCR coexistent dans l'adaptateur local : `OcrEngine`/`tesseract` en sous-processus pour P1 (une image), Docling/`TesseractCliOcrOptions` pour P5 (orchestration multi-zones). Les deux appellent en définitive le même binaire `tesseract`.
- Les modèles de mise en page de Docling doivent être préchargés pour l'image Docker du worker (P5-12, `scripts/preload_docling_models.py`).
