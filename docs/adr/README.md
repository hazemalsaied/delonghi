# Décisions d'architecture (ADR)

Chaque décision structurante du projet est consignée dans un ADR. Un ADR accepté n'est pas réécrit : il est remplacé par un nouvel ADR.

| ADR | Titre | DEC | Statut |
|-----|-------|-----|--------|
| [ADR-001](ADR-001-ports-et-adaptateurs.md) | Architecture ports et adaptateurs | DEC-01 | Acceptée |
| [ADR-002](ADR-002-depot-executable.md) | Dépôt exécutable, pas de bibliothèque publiée | DEC-02 | Acceptée |
| [ADR-003](ADR-003-deepseek-api-directe.md) | API directe de DeepSeek pour les modèles de langage | DEC-03 | Acceptée |
| [ADR-004](ADR-004-vision-deepseek-ocr-vertex.md) | DeepSeek-OCR via Vertex AI pour la vision | DEC-04 | Remplacée par ADR-023 |
| [ADR-005](ADR-005-docling-tesseract.md) | Docling et Tesseract pour l'extraction | DEC-05 | Acceptée |
| [ADR-006](ADR-006-storage-firestore.md) | Cloud Storage pour les fichiers, Firestore pour l'état | DEC-06 | Acceptée |
| [ADR-007](ADR-007-cloud-run-pubsub-scheduler.md) | Cloud Run, Pub/Sub et Cloud Scheduler | DEC-07 | Acceptée |
| [ADR-008](ADR-008-toc-deux-tours.md) | Table des matières en deux tours | DEC-08 | Acceptée |
| [ADR-009](ADR-009-plan-resumes-llm.md) | Plan de résumés par LLM, sans embeddings | DEC-09 | Acceptée |
| [ADR-010](ADR-010-langue-resumes-traductions.md) | Résumés dans la langue d'origine, traductions pour l'index | DEC-10 | Acceptée |
| [ADR-011](ADR-011-chunking-hybride.md) | Chunking hybride unique | DEC-11 | Acceptée |
| [ADR-012](ADR-012-slug-ascii-hash.md) | Slug ASCII translittéré avec suffixe de hash | DEC-12 | Acceptée |
| [ADR-013](ADR-013-heures-creuses.md) | Planification des étapes LLM aux heures creuses | DEC-13 | Acceptée |
| [ADR-014](ADR-014-demo-statique.md) | Démonstration statique sur Firebase Hosting | DEC-14 | Acceptée |
| [ADR-015](ADR-015-pas-enjeu-rgpd.md) | Pas d'enjeu RGPD spécifique | DEC-15 | Acceptée |
| [ADR-016](ADR-016-suppression-contenu-social.md) | Suppression de l'extraction de citations et de contenu social | DEC-16 | Acceptée |
| [ADR-017](ADR-017-langfuse-tracer.md) | Langfuse Cloud derrière un port Tracer | DEC-17 | Acceptée |
| [ADR-018](ADR-018-prompts-dans-depot.md) | Prompts gérés dans le dépôt | DEC-18 | Acceptée |
| [ADR-019](ADR-019-deux-sequences-validation.md) | Deux séquences séparées par une validation humaine | DEC-19 | Acceptée |
| [ADR-020](ADR-020-articles.md) | Traitement simplifié des articles | DEC-20 | Acceptée |
| [ADR-021](ADR-021-repli-vision-desactive.md) | Repli vision désactivé par défaut | DEC-21 | Acceptée |
| [ADR-022](ADR-022-jinja2-gabarits-prompts.md) | Gabarits de prompts rendus avec Jinja2 | DEC-22 | Acceptée |
| [ADR-023](ADR-023-vision-deepseek-v41-flash-vertex.md) | Vision par DeepSeek-V4.1-Flash géré sur Vertex AI | DEC-23 | Acceptée |
| [ADR-024](ADR-024-port-pdfreader.md) | Port PdfReader et détection de langue heuristique | DEC-24 | Acceptée |
| [ADR-025](ADR-025-pillow-tesseract-cli.md) | Images avec Pillow, OCR par le binaire Tesseract | DEC-25 | Acceptée |
| [ADR-026](ADR-026-port-imageprocessor.md) | Port ImageProcessor | DEC-26 | Acceptée |
| [ADR-027](ADR-027-port-extractor.md) | Port Extractor, OCR de P5 piloté par Docling | DEC-27 | Acceptée |
| [ADR-028](ADR-028-rapidfuzz-noyau.md) | `rapidfuzz` autorisé dans le noyau pour P6 | DEC-28 | Acceptée |
| [ADR-029](ADR-029-tiktoken-noyau.md) | `tiktoken` autorisé dans le noyau pour le comptage de tokens | DEC-29 | Acceptée |
| [ADR-030](ADR-030-lxml-noyau.md) | `lxml` autorisé dans le noyau pour la validation RelaxNG du TEI | DEC-30 | Acceptée |
| [ADR-031](ADR-031-declenchement-des-jobs-par-pubsub.md) | Déclenchement des Cloud Run Jobs par souscription Pub/Sub push | DEC-31 | Acceptée |
| [ADR-032](ADR-032-routage-du-front.md) | Routage du front avec React Router | DEC-32 | Acceptée |
| [ADR-033](ADR-033-extraction-par-tranches-de-pages.md) | Extraction de P5 par tranches de pages | DEC-33 | Acceptée |
| [ADR-034](ADR-034-statut-de-job-derive-des-etapes.md) | Statut d'un job dérivé des statuts de ses étapes | DEC-34 | Acceptée |
| [ADR-035](ADR-035-visibilite-couche-texte-pdfreader.md) | Détection de la visibilité de la couche texte (port PdfReader) | DEC-35 | Acceptée |

Modèle : [`TEMPLATE.md`](TEMPLATE.md).
