# Corpus de référence (QA-04)

Ce dossier contient les PDF utilisés par les tests golden (`tests/golden/`). **Tous doivent être libres de droits** (domaine public ou licence ouverte). Ils sont fournis par l'humain : Claude Code ne les télécharge pas.

Tant qu'un fichier manque, les tests golden qui en dépendent sont ignorés (`skip`) avec un message explicite.

## Fichiers attendus

| Fichier | Cas couvert | Exigences principales | Pistes de source |
|---------|-------------|-----------------------|------------------|
| `fr-native-bookmarks.pdf` | PDF natif français avec signets | P0-07, P4-02, P6, P7 | Gallica, Wikisource (export PDF) |
| `en-native-no-bookmarks.pdf` | PDF natif anglais sans signets, TDM imprimée en début de volume | P1, P4 textuel, P6 | Project Gutenberg (export PDF sans signets) |
| `fr-scanned.pdf` | PDF scanné français | P0-07, P1-05, P5 (Tesseract) | Gallica (fac-similé), Internet Archive |
| `ar-scanned-no-bookmarks.pdf` | PDF arabe scanné sans signets, chiffres indiens | P4-03, P4-05, P6-03, NFR-ML-02 | Bibliothèques numériques arabes d'œuvres libres de droits (statut à vérifier) |
| `fr-toc-at-end.pdf` | Livre français avec table des matières en fin de volume | P1-02 | Gallica |
| `roman-numerals-offset.pdf` | Pages liminaires en chiffres romains, décalage de pagination, planches hors texte | P6-03, P6-04, P6-07 | Gallica, Internet Archive |
| `double-page-cover.pdf` | Couverture scannée en page double | P2-03, P2-04 | Internet Archive |
| `article-short.pdf` | Article de moins de 25 pages sans TDM | P3-09, P8-09, P9-08 | arXiv ou HAL (licence ouverte) |

## Recommandations

- Garder chaque fichier court (10 à 60 pages, extraits si nécessaire) pour des tests rapides.
- Noter dans `SOURCES.md` la provenance exacte et la licence de chaque fichier.
- Ne jamais remplacer un fichier sans régénérer et relire les sorties attendues (`--update-golden`).
