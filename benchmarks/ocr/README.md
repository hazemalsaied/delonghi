# Benchmark OCR (QA-08)

Compare trois moteurs de reconnaissance de texte sur un jeu d'environ 20 pages
difficiles (manuscrites, scannées de mauvaise qualité, arabe, mise en page complexe…) :

- `tesseract` — local, via le port `OcrEngine` (ADR-005).
- `deepseek-v4.1-flash-maas` — modèle de vision sur Vertex AI.
- `gemini` — modèle de vision sur Vertex AI (`gemini-2.0-flash-001`).

## Ajouter une page

Chaque page est une paire de fichiers dans `pages/`, de même nom :

```
pages/
  p01.png   # image de la page (n'importe quel format accepté par Tesseract/Vertex)
  p01.txt   # transcription de référence, UTF-8, texte brut
  p02.jpg
  p02.txt
  ...
```

La transcription de référence doit être le texte exact de la page, tel qu'un lecteur
humain le lirait (y compris la ponctuation) : elle est comparée au texte produit par
chaque moteur après normalisation (`delonghi.core.text.normalize`, NFR-ML-02 — casse,
diacritiques et variantes de lettres arabes ne comptent donc pas comme des erreurs).

Une page sans transcription, ou une transcription sans image correspondante, est
ignorée (voir `run.discover_pages`).

## Lancer le benchmark

```bash
uv run python -m benchmarks.ocr.run
```

Nécessite les identifiants Vertex AI (ADC) configurés dans l'environnement — ce script
appelle réellement les API (coût facturé, QA-06), donc son test associé
(`tests/unit/ocr_benchmark/test_ocr_run.py::test_benchmark_runs_over_the_real_corpus`)
est marqué `@pytest.mark.live` et ignoré par défaut (`uv run pytest -m live` pour le
lancer explicitement). Sans page dans `pages/`, le script écrit un rapport vide sans
appeler aucun moteur.

Écrit `report.md` : un tableau récapitulatif par moteur (CER, WER, temps moyen, coût
total, ce dernier relevé sur le `UsageLedger` et tarifé depuis `config/pricing.yaml`,
USE-02) puis le détail page par page. Ce rapport alimentera le README public.
