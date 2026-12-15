# Tickets

Vue d'ensemble des 64 tickets de `docs/tasks/`. Chaque entrée donne son titre et deux
phrases : ce que le ticket fait, et ce qu'il faut en retenir.

La référence reste `docs/tasks/T-NNN.md` : ce fichier résume, il ne fait pas foi. L'ordre
de réalisation est dans `docs/plan/ROADMAP.md`, les exigences dans `SPEC.md`, et la
couverture par les tests dans `docs/TRACEABILITY.md`.

**Dossiers et fichiers** : relevés dans l'historique git (les commits `T-NNN: …`), et non
dans la section « Fichiers concernés » des tickets — ce qui a été réellement touché, pas ce
qui était prévu. Les dossiers sont les trois plus chargés, avec leur nombre de fichiers ;
les fichiers sont listés implémentation d'abord (`src/`, `web/src/`, `scripts/`, `infra/`,
`prompts/`), puis configuration, tests et documentation, et **plafonnés à douze** — la
médiane est de quinze fichiers par ticket et le maximum de trente-neuf. Pour la liste
complète d'un ticket :

```bash
git log --no-merges --format=%h --grep '^T-050' | xargs -I{} git show --stat {}
```

`docs/TRACEABILITY.md` et le ticket lui-même sont exclus des décomptes : ils changent à
chaque ticket et ne disent rien de son périmètre.

**État au 2026-12-15 : 61 terminés, 3 ouverts.** Les trois ouverts attendent tous une
décision ou une donnée humaine ; ils sont regroupés à la fin.

---

## Phase 0 — Fondations

### T-001 — Échafaudage du dépôt Python et CI ✅
Met en place le squelette exécutable : gestion du projet avec `uv`, arborescence des
paquets, outils de qualité et intégration continue. À la fin, `uv run delonghi --help`
répond et la CI est verte, ce qui rend tout le reste vérifiable.

*Dossiers* — `(racine)` (4) · `src/delonghi/cli/` (2) · `src/delonghi/` (2)

*Fichiers (28)* — `src/delonghi/__init__.py`, `src/delonghi/adapters/__init__.py`, `src/delonghi/adapters/gcp/__init__.py`, `src/delonghi/adapters/local/__init__.py`, `src/delonghi/adapters/providers/__init__.py`, `src/delonghi/api/__init__.py`, `src/delonghi/cli/__init__.py`, `src/delonghi/cli/main.py`, `src/delonghi/core/__init__.py`, `src/delonghi/py.typed`, `src/delonghi/worker/__init__.py`, `infra/.gitkeep`, + 16 autres
### T-002 — Modèles de données Pydantic et JSON Schema ✅
Définit les entités du §14.2 — `Book`, `TocEntry`, `Node`, `SummaryPlan`, `Chunk`,
`IngestionJob`, `UsageRecord`… — et la génération des JSON Schema publiés. Toute valeur
produite porte sa provenance et une valeur `manual` n'est jamais écrasée (GEN-14, GEN-15).

*Dossiers* — `src/delonghi/core/models/` (14) · `tests/unit/models/` (3) · `schemas/v1/` (2)

*Fichiers (22)* — `src/delonghi/core/models/__init__.py`, `src/delonghi/core/models/base.py`, `src/delonghi/core/models/book.py`, `src/delonghi/core/models/chunk.py`, `src/delonghi/core/models/enums.py`, `src/delonghi/core/models/jobs.py`, `src/delonghi/core/models/provenance.py`, `src/delonghi/core/models/structure.py`, `src/delonghi/core/models/summaries.py`, `src/delonghi/core/models/thematic.py`, `src/delonghi/core/models/toc.py`, `src/delonghi/core/models/translation.py`, + 10 autres
### T-003 — Configuration du pipeline et presets ✅
Implémente `PipelineConfig`, son chargement YAML avec surcharges, les presets et la
génération de `config.schema.json`. Ce schéma est ce qui permettra au front de construire
son panneau de réglages sans recopier la liste des options (CFG-03).

*Dossiers* — `src/delonghi/core/` (3) · `src/delonghi/core/models/` (2) · `docs/tasks/` (2)

*Fichiers (10)* — `src/delonghi/core/config.py`, `src/delonghi/core/errors.py`, `src/delonghi/core/models/__init__.py`, `src/delonghi/core/models/enums.py`, `src/delonghi/core/schema_export.py`, `schemas/v1/config.schema.json`, `tests/unit/models/test_schema_export.py`, `tests/unit/test_config.py`, `docs/tasks/T-007.md`, `docs/tasks/T-034.md`
### T-004 — Ports et faux adaptateurs ✅
Définit les protocoles des dix ports du §4.2 et un faux en mémoire pour chacun. C'est la
pièce qui rend le noyau testable sans GCP, sans Docling et sans appel de modèle.

*Dossiers* — `src/delonghi/core/ports/` (12) · `tests/fakes/` (6) · `src/delonghi/core/` (3)

*Fichiers (25)* — `src/delonghi/core/container.py`, `src/delonghi/core/errors.py`, `src/delonghi/core/model_calls.py`, `src/delonghi/core/ports/__init__.py`, `src/delonghi/core/ports/calls.py`, `src/delonghi/core/ports/clock.py`, `src/delonghi/core/ports/events.py`, `src/delonghi/core/ports/llm.py`, `src/delonghi/core/ports/metadata_source.py`, `src/delonghi/core/ports/ocr.py`, `src/delonghi/core/ports/state_store.py`, `src/delonghi/core/ports/storage.py`, + 13 autres
### T-005 — Chemins d'artefacts et slug ✅
Implémente le calcul du slug et le module des chemins logiques des artefacts (§6). Aucun
chemin n'est construit à la main ailleurs, ce qui garde `runs/{slug}/v{n}/{NN}_{étape}/`
cohérent partout.

*Dossiers* — `src/delonghi/core/` (2) · `schemas/v1/` (1) · `tests/unit/` (1)

*Fichiers (5)* — `src/delonghi/core/models/book.py`, `src/delonghi/core/naming.py`, `src/delonghi/core/paths.py`, `schemas/v1/book.schema.json`, `tests/unit/test_naming_paths.py`
### T-006 — Adaptateurs locaux : système de fichiers et SQLite ✅
Fournit `LocalStorage` (dossier `./runs/`) et `SqliteStateStore`, que la CLI utilise.
Le pipeline tourne donc entièrement en local, sans compte ni infrastructure.

*Dossiers* — `tests/contracts/` (4) · `src/delonghi/adapters/local/` (3) · `.claude/rules/` (1)

*Fichiers (10)* — `src/delonghi/adapters/local/schema.sql`, `src/delonghi/adapters/local/state_store.py`, `src/delonghi/adapters/local/storage.py`, `src/delonghi/core/artifacts.py`, `tests/contracts/__init__.py`, `tests/contracts/conftest.py`, `tests/contracts/test_state_store_contract.py`, `tests/contracts/test_storage_contract.py`, `tests/unit/adapters/test_local_adapters.py`, `.claude/rules/tests.md`
### T-007 — Contrat d'étape et orchestrateur ✅
Implémente le protocole `Step`, le registre des étapes et l'orchestrateur : statuts,
dépendances, erreurs, nouvelles tentatives et invalidation des étapes en aval. C'est le
seul endroit qui décide qu'une étape peut tourner, et il enregistre chaque changement
d'état dans le `StateStore`.

*Dossiers* — `src/delonghi/core/` (4) · `src/delonghi/core/steps/` (2) · `tests/fakes/` (1)

*Fichiers (9)* — `src/delonghi/core/errors.py`, `src/delonghi/core/orchestrator.py`, `src/delonghi/core/ports/clock.py`, `src/delonghi/core/prompts.py`, `src/delonghi/core/retry.py`, `src/delonghi/core/steps/__init__.py`, `src/delonghi/core/steps/base.py`, `tests/fakes/infrastructure.py`, `tests/unit/test_orchestrator.py`
### T-008 — Séquences A et B et états du document ✅
Découpe le pipeline en deux séquences séparées par une validation humaine, avec la machine
à états du document (§5.3) et les alertes de qualité. La séquence B ne démarre jamais avant
que la TDM et le plan de résumés aient été validés (SEQ-02).

*Dossiers* — `src/delonghi/core/` (5) · `docs/tasks/` (3) · `src/delonghi/core/models/` (2)

*Fichiers (12)* — `src/delonghi/core/errors.py`, `src/delonghi/core/models/__init__.py`, `src/delonghi/core/models/toc.py`, `src/delonghi/core/orchestrator.py`, `src/delonghi/core/review.py`, `src/delonghi/core/sequences.py`, `src/delonghi/core/state_machine.py`, `src/delonghi/core/steps/__init__.py`, `tests/unit/test_sequences.py`, `docs/tasks/T-027.md`, `docs/tasks/T-029.md`, `docs/tasks/T-030.md`
### T-009 — Registre de consommation et grille tarifaire ✅
Calcule les coûts depuis `config/pricing.yaml`, tient le `UsageLedger` et applique les
quotas. Chaque appel de modèle est enregistré, y compris quand il échoue (USE-07) : un
appel raté coûte quand même.

*Dossiers* — `src/delonghi/core/` (6) · `tests/unit/` (2) · `src/delonghi/core/ports/` (2)

*Fichiers (17)* — `src/delonghi/adapters/local/usage_ledger.py`, `src/delonghi/core/container.py`, `src/delonghi/core/errors.py`, `src/delonghi/core/model_calls.py`, `src/delonghi/core/orchestrator.py`, `src/delonghi/core/ports/calls.py`, `src/delonghi/core/ports/usage_ledger.py`, `src/delonghi/core/pricing.py`, `src/delonghi/core/steps/__init__.py`, `src/delonghi/core/usage.py`, `config/pricing.yaml`, `tests/contracts/conftest.py`, + 5 autres
### T-010 — Traceur : NoopTracer et LangfuseTracer ✅
Implémente le port `Tracer` et ses deux adaptateurs, avec la hiérarchie session / trace /
span / génération. Une panne de Langfuse ne fait jamais échouer un appel de modèle
(OBS-13) : l'observabilité ne doit pas devenir une cause de panne.

*Dossiers* — `tests/unit/` (2) · `(racine)` (2) · `src/delonghi/adapters/providers/` (2)

*Fichiers (9)* — `src/delonghi/adapters/providers/langfuse_tracer.py`, `src/delonghi/adapters/providers/noop_tracer.py`, `src/delonghi/core/tracing.py`, `tests/integration/test_langfuse_live.py`, `tests/unit/adapters/test_tracers.py`, `tests/unit/test_scaffold.py`, `tests/unit/test_usage_pricing.py`, `pyproject.toml`, `uv.lock`
### T-011 — Fournisseur DeepSeek (LLMProvider) ✅
Branche DeepSeek derrière le port `LLMProvider`, avec sortie structurée validée par
Pydantic et attribution des rôles `light` et `strong`. Tout appel alimente le registre de
consommation et le traceur, sans exception.

*Dossiers* — `tests/cassettes/deepseek/` (6) · `src/delonghi/core/` (3) · `(racine)` (2)

*Fichiers (19)* — `src/delonghi/adapters/providers/deepseek.py`, `src/delonghi/adapters/providers/structured.py`, `src/delonghi/core/errors.py`, `src/delonghi/core/model_calls.py`, `src/delonghi/core/ports/llm.py`, `src/delonghi/core/prompts.py`, `prompts/README.md`, `prompts/ai04_invalid_output_retry.v1.md`, `tests/cassettes/deepseek/bad_request.json`, `tests/cassettes/deepseek/structured_invalid_then_valid.json`, `tests/cassettes/deepseek/structured_invalid_twice.json`, `tests/cassettes/deepseek/structured_valid.json`, + 7 autres
### T-012 — Fournisseur Vertex AI (vision, Gemini en option) ✅
Ajoute le fournisseur de vision sur Vertex AI (DeepSeek-V4.1-Flash géré, point d'accès
compatible OpenAI) et Gemini en option. Le modèle et la région restent configurables, la
disponibilité des modèles gérés n'étant pas garantie dans la durée (AI-02).

*Dossiers* — `tests/cassettes/vertex/` (6) · `src/delonghi/adapters/providers/` (4) · `(racine)` (2)

*Fichiers (18)* — `src/delonghi/adapters/providers/deepseek.py`, `src/delonghi/adapters/providers/openai_compat.py`, `src/delonghi/adapters/providers/structured.py`, `src/delonghi/adapters/providers/vertex.py`, `config/pricing.yaml`, `tests/cassettes/vertex/chat_text.json`, `tests/cassettes/vertex/gemini_vision.json`, `tests/cassettes/vertex/vision_ocr_text.json`, `tests/cassettes/vertex/vision_rate_limited_then_ok.json`, `tests/cassettes/vertex/vision_toc_invalid_then_valid.json`, `tests/cassettes/vertex/vision_toc_structured.json`, `tests/fakes/http_replay.py`, + 6 autres
### T-013 — CLI : socle et commandes de consultation ✅
Pose la structure de la CLI — options communes, résolution PDF ou slug, codes de sortie,
sortie JSON — et les commandes `status`, `artifacts`, `usage` et `schema`. C'est l'entrée
par laquelle tout le pipeline s'inspecte sans interface.

*Dossiers* — `src/delonghi/cli/commands/` (5) · `src/delonghi/cli/` (3) · `src/delonghi/core/ports/` (2)

*Fichiers (14)* — `src/delonghi/adapters/local/storage.py`, `src/delonghi/cli/commands/__init__.py`, `src/delonghi/cli/commands/artifacts.py`, `src/delonghi/cli/commands/schema.py`, `src/delonghi/cli/commands/status.py`, `src/delonghi/cli/commands/usage.py`, `src/delonghi/cli/main.py`, `src/delonghi/cli/resolve.py`, `src/delonghi/cli/runtime.py`, `src/delonghi/core/ports/__init__.py`, `src/delonghi/core/ports/storage.py`, `tests/contracts/test_storage_contract.py`, + 2 autres
### T-014 — Corpus de référence, cassettes, tests golden et traçabilité ✅
Outille les tests golden, les cassettes de réponses de modèles et le script de
traçabilité. Aucun test ne fait d'appel réseau hors du marqueur `live` (QA-06), ce qui rend
la suite reproductible.

*Dossiers* — `docs/tasks/` (13) · `tests/unit/` (3) · `tests/plugins/` (3)

*Fichiers (26)* — `scripts/trace.py`, `scripts/trace_exemptions.txt`, `config/pricing.yaml`, `tests/conftest.py`, `tests/fakes/http_replay.py`, `tests/fixtures/pricing_test.yaml`, `tests/plugins/__init__.py`, `tests/plugins/golden.py`, `tests/plugins/network_guard.py`, `tests/unit/adapters/test_deepseek.py`, `tests/unit/test_test_harness.py`, `tests/unit/test_trace.py`, + 14 autres
### T-052 — Fournisseur Claude via Vertex AI (optionnel) ✅
Rend Claude attribuable à un rôle texte, par l'API Anthropic de Vertex (`rawPredict`,
format Messages) et non par le point d'accès compatible OpenAI, d'où un adaptateur
distinct. Appel HTTP direct, sans dépendance nouvelle ; la clé tarifaire
(`claude/claude-sonnet-5-5`, vérifiée) a été renseignée le 2026-12-14 dans
`config/pricing.yaml`. Reste à brancher Claude sur un rôle (`strong` ou autre) dans
`config/default.yaml` si on veut l'utiliser — `models.strong` pointe encore vers DeepSeek.

*Dossiers* — `tests/cassettes/vertex/` (5) · `tests/integration/` (1) · `config/` (1)

*Fichiers (10)* — `src/delonghi/adapters/providers/vertex_claude.py`, `src/delonghi/adapters/registry.py`, `config/pricing.yaml`, `tests/cassettes/vertex/claude_bad_request.json`, `tests/cassettes/vertex/claude_no_text_block.json`, `tests/cassettes/vertex/claude_structured_invalid_then_valid.json`, `tests/cassettes/vertex/claude_text.json`, `tests/cassettes/vertex/claude_transient_then_ok.json`, `tests/integration/test_vertex_claude_live.py`, `tests/unit/adapters/test_vertex_claude.py`
---

## Phase 1 — Pages liminaires

### T-015 — Normalisation du texte et systèmes de numérotation ✅
Implémente la normalisation pour comparaison (français, anglais, arabe) et la conversion
des numéros de page — arabes, romains, indiens, persans. La normalisation ne sert qu'aux
comparaisons : le texte original n'est jamais modifié (NFR-ML-03).

*Dossiers* — `src/delonghi/core/text/` (4) · `src/delonghi/core/` (1) · `tests/unit/` (1)

*Fichiers (6)* — `src/delonghi/core/errors.py`, `src/delonghi/core/text/__init__.py`, `src/delonghi/core/text/languages.py`, `src/delonghi/core/text/normalize.py`, `src/delonghi/core/text/numerals.py`, `tests/unit/test_text.py`
### T-016 — P0 — Ingestion et diagnostic ✅
Première étape du pipeline : hash, slug, copie du source, diagnostic page par page,
signets, XMP, langue, et type natif / scanné / mixte. Son critère d'acceptation à 100 % du
corpus a été reporté, faute de corpus conforme — voir T-053.

*Dossiers* — `tests/golden/expected/p0/` (7) · `tests/fakes/` (5) · `src/delonghi/core/` (3)

*Fichiers (30)* — `src/delonghi/adapters/local/pdf_reader.py`, `src/delonghi/core/container.py`, `src/delonghi/core/errors.py`, `src/delonghi/core/models/__init__.py`, `src/delonghi/core/models/diagnosis.py`, `src/delonghi/core/pdf_metadata.py`, `src/delonghi/core/ports/__init__.py`, `src/delonghi/core/ports/pdf.py`, `src/delonghi/core/steps/p0_ingest.py`, `src/delonghi/core/text/language.py`, `tests/fakes/__init__.py`, `tests/fakes/_conformance.py`, + 18 autres
### T-017 — P1 — Descripteurs de pages, OCR basse résolution et vignettes ✅
Ajoute l'adaptateur Tesseract et construit les descripteurs des pages liminaires, avec OCR
basse résolution et repli vision pour les pages scannées illisibles. Les vignettes
produites ici serviront plus tard à la galerie de couverture.

*Dossiers* — `(racine)` (3) · `tests/fakes/` (2) · `tests/unit/adapters/` (2)

*Fichiers (17)* — `src/delonghi/adapters/local/pdf_reader.py`, `src/delonghi/adapters/local/tesseract_ocr.py`, `src/delonghi/core/errors.py`, `src/delonghi/core/ports/pdf.py`, `src/delonghi/core/steps/p1_preanalysis/__init__.py`, `src/delonghi/core/steps/p1_preanalysis/descriptors.py`, `tests/fakes/infrastructure.py`, `tests/fakes/pdf_builder.py`, `tests/unit/adapters/test_pdf_reader.py`, `tests/unit/adapters/test_tesseract.py`, `tests/unit/steps/test_p1_descriptors.py`, `docs/adr/ADR-025-pillow-tesseract-cli.md`, + 5 autres
### T-018 — P1 — Classification des pages par LLM ✅
Fait classer les pages liminaires par le modèle léger — couverture, titre, métadonnées,
TDM — et analyse les dernières pages quand c'est utile. C'est cette classification qui
dirige les étapes suivantes vers les bonnes pages.

*Dossiers* — `(racine)` (1) · `tests/unit/steps/` (1) · `src/delonghi/core/models/` (1)

*Fichiers (8)* — `src/delonghi/core/models/preanalysis.py`, `src/delonghi/core/steps/p1_preanalysis/step.py`, `prompts/p1_preanalysis_visual.v1.md`, `tests/golden/labels/p1_pages.example.yaml`, `tests/golden/test_p1_corpus.py`, `tests/unit/steps/test_p1_step.py`, `docs/tasks/T-053.md`, `SPEC.md`
### T-019 — P2 — Couverture et rectifications ✅
Extrait la couverture et offre ses rectifications : autre page, recadrage, téléversement,
récupération par ISBN. Un document issu d'un lot se rectifie comme un document unitaire
(P2-07).

*Dossiers* — `tests/fakes/` (4) · `src/delonghi/core/ports/` (3) · `src/delonghi/core/` (3)

*Fichiers (18)* — `src/delonghi/adapters/local/image_ops.py`, `src/delonghi/core/container.py`, `src/delonghi/core/cover_ops.py`, `src/delonghi/core/errors.py`, `src/delonghi/core/ports/__init__.py`, `src/delonghi/core/ports/image.py`, `src/delonghi/core/ports/metadata_source.py`, `src/delonghi/core/steps/p2_cover.py`, `tests/fakes/__init__.py`, `tests/fakes/_conformance.py`, `tests/fakes/infrastructure.py`, `tests/fakes/registry.py`, + 6 autres
### T-020 — P3 — Métadonnées explicites, ISBN et OpenLibrary ✅
Extrait les métadonnées des pages de titre et de copyright, valide les ISBN et enrichit
depuis OpenLibrary. Chaque valeur garde sa provenance et ses règles de fusion, de sorte
qu'une donnée externe n'écrase pas une donnée lue dans le document.

*Dossiers* — `(racine)` (2) · `docs/tasks/` (2) · `src/delonghi/core/models/` (1)

*Fichiers (13)* — `src/delonghi/adapters/providers/openlibrary.py`, `src/delonghi/core/isbn.py`, `src/delonghi/core/models/metadata.py`, `src/delonghi/core/steps/p3_metadata.py`, `tests/golden/labels/p3_metadata.example.yaml`, `tests/golden/test_p3_corpus.py`, `tests/unit/adapters/test_openlibrary.py`, `tests/unit/steps/test_p3_metadata.py`, `tests/unit/test_isbn.py`, `docs/tasks/T-030.md`, `docs/tasks/T-053.md`, `pyproject.toml`, + 1 autres
### T-021 — Type de document : livre ou article ✅
Classe le document en `book` ou `article` et en tire les conséquences sur le pipeline et la
revue. Un article n'a pas de TDM à vérifier : les étapes concernées sont marquées
`skipped` plutôt que forcées.

*Dossiers* — `src/delonghi/core/` (3) · `tests/unit/` (2) · `src/delonghi/core/steps/` (1)

*Fichiers (8)* — `src/delonghi/core/document_kind.py`, `src/delonghi/core/review.py`, `src/delonghi/core/sequences.py`, `src/delonghi/core/steps/p3_metadata.py`, `tests/unit/steps/test_p3_metadata.py`, `tests/unit/test_document_kind.py`, `tests/unit/test_sequences.py`, `docs/tasks/T-022.md`
### T-022 — P4 — Brouillon de TDM : signets et méthode textuelle ✅
Construit un premier brouillon de table des matières à partir des signets puis du texte,
avec un score de qualité. Ce score décide si la méthode visuelle, plus coûteuse, doit être
tentée.

*Dossiers* — `src/delonghi/core/models/` (2) · `src/delonghi/core/toc/` (2) · `src/delonghi/core/steps/` (1)

*Fichiers (6)* — `src/delonghi/core/models/__init__.py`, `src/delonghi/core/models/toc.py`, `src/delonghi/core/steps/p4_toc_draft.py`, `src/delonghi/core/toc/__init__.py`, `src/delonghi/core/toc/score.py`, `tests/unit/steps/test_p4_toc_draft.py`
### T-023 — P4 — Méthode visuelle de lecture de la TDM ✅
Lit la TDM en capturant les pages et en les faisant analyser par un modèle de vision.
Obligatoire pour un document arabe sans signets, où les deux autres méthodes échouent.

*Dossiers* — `tests/unit/steps/` (2) · `docs/tasks/` (1) · `src/delonghi/core/steps/` (1)

*Fichiers (4)* — `src/delonghi/core/steps/p4_toc_draft.py`, `tests/unit/steps/test_p4_toc_draft.py`, `tests/unit/steps/test_p4_visual.py`, `docs/tasks/T-053.md`
---

## Phase 2 — Contenu, structure et séquence A

### T-024 — P5 — Extraction du contenu avec Docling et Tesseract ✅
Branche Docling derrière le port `Extractor`, conserve blocs, positions et numéros
imprimés, et nettoie le flux de texte. Le noyau n'importe jamais Docling : il ne parle
qu'au port.

*Dossiers* — `tests/unit/` (3) · `(racine)` (3) · `docs/adr/` (3)

*Fichiers (24)* — `src/delonghi/adapters/local/docling_extractor.py`, `src/delonghi/core/artifacts.py`, `src/delonghi/core/container.py`, `src/delonghi/core/models/__init__.py`, `src/delonghi/core/models/extraction.py`, `src/delonghi/core/ports/__init__.py`, `src/delonghi/core/ports/extractor.py`, `src/delonghi/core/steps/p5_extract.py`, `src/delonghi/core/text/cleanup.py`, `scripts/preload_docling_models.py`, `tests/fakes/__init__.py`, `tests/fakes/infrastructure.py`, + 12 autres
### T-025 — P5 — Notes, images, tableaux et figures ✅
Conserve pour chaque page ses notes de bas de page, images, tableaux et figures, dans des
fichiers dédiés et référencés. C'est ce qui permettra au lecteur d'afficher ces éléments
page par page (UI-23).

*Dossiers* — `src/delonghi/core/models/` (3) · `docs/adr/` (1) · `src/delonghi/core/steps/` (1)

*Fichiers (8)* — `src/delonghi/adapters/local/docling_extractor.py`, `src/delonghi/core/models/__init__.py`, `src/delonghi/core/models/elements.py`, `src/delonghi/core/models/extraction.py`, `src/delonghi/core/steps/p5_extract.py`, `tests/unit/adapters/test_docling_extractor.py`, `tests/unit/steps/test_p5_elements.py`, `docs/adr/ADR-027-port-extractor.md`
### T-026 — P5 — Repli vision optionnel ✅
Fait retraiter par un modèle de vision les pages dont l'extraction est peu fiable,
désactivé par défaut et forçable par page ou par document. Chaque page retraitée est
marquée `ocr_fallback`, ce qui rend la proportion mesurable (NFR-41).

*Dossiers* — `tests/unit/steps/` (2) · `src/delonghi/core/steps/` (1) · `prompts/` (1)

*Fichiers (5)* — `src/delonghi/core/models/extraction.py`, `src/delonghi/core/steps/p5_extract.py`, `prompts/p5_extract_vision.v1.md`, `tests/unit/steps/test_p5_extract.py`, `tests/unit/steps/test_p5_vision_fallback.py`
### T-027 — P6 — Vérification de la TDM ✅
Deuxième tour sur la table des matières : recherche approximative des titres, segments de
décalage, contrôle par les numéros imprimés, statuts et alertes. C'est l'étape qui
distingue une TDM vérifiée d'une TDM devinée.

*Dossiers* — `(racine)` (3) · `tests/unit/` (3) · `docs/adr/` (2)

*Fichiers (13)* — `src/delonghi/core/steps/p6_toc_verify.py`, `src/delonghi/core/toc/matching.py`, `src/delonghi/core/toc/offsets.py`, `tests/unit/steps/test_p6_toc_verify.py`, `tests/unit/test_scaffold.py`, `tests/unit/test_sequences.py`, `tests/unit/test_toc_offsets.py`, `docs/adr/ADR-028-rapidfuzz-noyau.md`, `docs/adr/README.md`, `.claude/rules/core.md`, `SPEC.md`, `pyproject.toml`, + 1 autres
### T-028 — P7 — Structure du document ✅
Construit l'arbre du document depuis la TDM vérifiée, avec types, identifiants stables et
comptage des tokens. Les identifiants stables sont ce qui permet aux résumés et aux chunks
de désigner les mêmes nœuds d'une version à l'autre.

*Dossiers* — `(racine)` (3) · `src/delonghi/core/models/` (2) · `docs/adr/` (2)

*Fichiers (12)* — `src/delonghi/core/data/tiktoken_cache/9b5ad71b2ce5302211f9c61530b329a4922fc6a4`, `src/delonghi/core/models/__init__.py`, `src/delonghi/core/models/structure.py`, `src/delonghi/core/steps/p7_structure.py`, `src/delonghi/core/tokens.py`, `tests/unit/steps/test_p7_structure.py`, `docs/adr/ADR-029-tiktoken-noyau.md`, `docs/adr/README.md`, `.claude/rules/core.md`, `SPEC.md`, `pyproject.toml`, `uv.lock`
### T-029 — P8 — Plan de résumés ✅
Fait planifier par un modèle le découpage des résumés, puis vérifie les invariants du plan.
Un plan révisé par un humain est refusé s'il viole un invariant, jamais réparé en silence
(P8-05).

*Dossiers* — `src/delonghi/core/` (3) · `src/delonghi/core/plan/` (2) · `src/delonghi/core/steps/` (2)

*Fichiers (15)* — `src/delonghi/core/docling_text.py`, `src/delonghi/core/models/__init__.py`, `src/delonghi/core/models/summaries.py`, `src/delonghi/core/plan/__init__.py`, `src/delonghi/core/plan/invariants.py`, `src/delonghi/core/review.py`, `src/delonghi/core/sequences.py`, `src/delonghi/core/steps/p7_structure.py`, `src/delonghi/core/steps/p8_summary_plan.py`, `prompts/p8_summary_plan.v1.md`, `schemas/v1/book.schema.json`, `tests/unit/steps/test_p8_summary_plan.py`, + 3 autres
### T-030 — CLI : séquence A, revue et validation en local ✅
Ajoute `analyze`, `batch`, `step`, `review`, `validate`, `toc --edit` et `run` pour
exécuter toute la séquence A en local. La revue et la validation existent donc en ligne de
commande avant d'exister dans l'interface.

*Dossiers* — `src/delonghi/cli/commands/` (7) · `src/delonghi/adapters/local/` (2) · `src/delonghi/cli/` (2)

*Fichiers (15)* — `src/delonghi/adapters/local/clock.py`, `src/delonghi/adapters/local/event_publisher.py`, `src/delonghi/adapters/registry.py`, `src/delonghi/cli/commands/analyze.py`, `src/delonghi/cli/commands/batch.py`, `src/delonghi/cli/commands/review.py`, `src/delonghi/cli/commands/run.py`, `src/delonghi/cli/commands/step.py`, `src/delonghi/cli/commands/toc.py`, `src/delonghi/cli/commands/validate.py`, `src/delonghi/cli/main.py`, `src/delonghi/cli/pipeline.py`, + 3 autres
---

## Phase 3 — Génération, traduction et exports

### T-032 — P9 — Résumés map-reduce ✅
Génère les résumés selon le plan, dans la langue du document, avec cache de contexte et
longueurs exprimées en tokens. Les résumés sont du contenu généré : ils sont identifiés
comme tels partout où ils s'affichent (UI-05).

*Dossiers* — `src/delonghi/core/models/` (2) · `tests/unit/steps/` (1) · `src/delonghi/core/steps/` (1)

*Fichiers (4)* — `src/delonghi/core/models/__init__.py`, `src/delonghi/core/models/summaries.py`, `src/delonghi/core/steps/p9_summarize.py`, `tests/unit/steps/test_p9_summarize.py`
### T-033 — P10 — Métadonnées thématiques ✅
Produit les métadonnées implicites — thèmes, sujets, entités — depuis la TDM vérifiée et le
résumé général. Les entités gardent leur forme d'origine, sans translittération.

*Dossiers* — `src/delonghi/core/models/` (2) · `src/delonghi/core/steps/` (1) · `tests/unit/steps/` (1)

*Fichiers (4)* — `src/delonghi/core/models/__init__.py`, `src/delonghi/core/models/thematic.py`, `src/delonghi/core/steps/p10_thematic.py`, `tests/unit/steps/test_p10_thematic.py`
### T-034 — P11 — Traduction pour l'index et profils de traduction ✅
Traduit titres, TDM, résumés, thèmes et sujets vers les langues cibles, avec profils,
glossaires et règle des entités nommées. Le texte intégral n'est jamais traduit (GEN-02) :
seul l'index l'est.

*Dossiers* — `src/delonghi/core/translation/` (3) · `tests/unit/translation/` (2) · `src/delonghi/core/models/` (2)

*Fichiers (11)* — `src/delonghi/core/errors.py`, `src/delonghi/core/models/__init__.py`, `src/delonghi/core/models/translation.py`, `src/delonghi/core/steps/p11_translate.py`, `src/delonghi/core/translation/__init__.py`, `src/delonghi/core/translation/checks.py`, `src/delonghi/core/translation/profiles.py`, `tests/unit/steps/test_p11_translate.py`, `tests/unit/translation/test_checks.py`, `tests/unit/translation/test_profiles.py`, `docs/tasks/T-038.md`
### T-035 — P12 — Chunking ✅
Découpe le contenu en chunks hybrides, dans les limites des nœuds, avec titres injectés et
identifiants stables. Pas d'embeddings et pas d'index : le projet produit les chunks, il ne
les indexe pas (GEN-01).

*Dossiers* — `scripts/` (1) · `src/delonghi/core/` (1) · `tests/unit/steps/` (1)

*Fichiers (4)* — `src/delonghi/core/docling_text.py`, `src/delonghi/core/steps/p12_chunk.py`, `scripts/trace_exemptions.txt`, `tests/unit/steps/test_p12_chunk.py`
### T-036 — P13 — Exports JSON, JSONL, Markdown et événements ✅
Produit les exports JSON, JSONL et Markdown, et publie les événements de fin d'ingestion.
Ces événements sont ce qui déclenchera les workers côté GCP (ARCH-40).

*Dossiers* — `src/delonghi/core/steps/p13_export/` (4) · `tests/unit/steps/` (1) · `src/delonghi/core/` (1)

*Fichiers (7)* — `src/delonghi/core/events.py`, `src/delonghi/core/steps/p13_export/__init__.py`, `src/delonghi/core/steps/p13_export/json_export.py`, `src/delonghi/core/steps/p13_export/markdown_export.py`, `src/delonghi/core/steps/p13_export/step.py`, `tests/unit/steps/test_p13_export.py`, `tests/unit/test_events.py`
### T-037 — P13 — Export XML TEI ✅
Produit l'export TEI P5 avec un sous-ensemble ODD documenté, validé automatiquement à la
production. Un export invalide échoue au lieu d'être publié.

*Dossiers* — `(racine)` (3) · `src/delonghi/core/steps/p13_export/` (2) · `schemas/tei/` (2)

*Fichiers (13)* — `src/delonghi/core/errors.py`, `src/delonghi/core/steps/p13_export/step.py`, `src/delonghi/core/steps/p13_export/tei_export.py`, `schemas/tei/README.md`, `schemas/tei/delonghi.rng`, `tests/golden/test_p13_tei_corpus.py`, `tests/unit/steps/test_p13_export.py`, `tests/unit/steps/test_tei_export.py`, `docs/adr/ADR-030-lxml-noyau.md`, `.claude/rules/core.md`, `SPEC.md`, `pyproject.toml`, + 1 autres
### T-038 — Planification aux heures creuses et commande generate ✅
Planifie les étapes qui appellent des modèles selon les fenêtres tarifaires, et ajoute
`generate`, `translate` et `export` pour finir le pipeline en local. Une étape n'est
différée que si l'heure courante est réellement en période pleine (SCH-03).

*Dossiers* — `src/delonghi/cli/commands/` (5) · `tests/unit/cli/` (5) · `src/delonghi/core/` (3)

*Fichiers (19)* — `src/delonghi/cli/commands/batch.py`, `src/delonghi/cli/commands/export.py`, `src/delonghi/cli/commands/generate.py`, `src/delonghi/cli/commands/run.py`, `src/delonghi/cli/commands/translate.py`, `src/delonghi/cli/main.py`, `src/delonghi/cli/pipeline.py`, `src/delonghi/core/container.py`, `src/delonghi/core/scheduling.py`, `src/delonghi/core/sequences.py`, `src/delonghi/core/steps/registry.py`, `tests/golden/test_nfr12_300_pages_duration.py`, + 7 autres
### T-039 — Évaluation des résumés et jeux de données Langfuse ✅
Met en place l'évaluation des résumés — fidélité, couverture, base extractive,
échantillonnage humain — et sa publication dans Langfuse. Elle donne une mesure de qualité
là où l'œil ne suffit pas.

*Dossiers* — `benchmarks/summaries/` (6) · `tests/unit/summary_benchmark/` (4) · `benchmarks/summaries/cases/` (1)

*Fichiers (15)* — `src/delonghi/adapters/providers/langfuse_datasets.py`, `prompts/eval_summary_judge.v1.md`, `tests/unit/adapters/test_langfuse_datasets.py`, `tests/unit/summary_benchmark/test_extractive.py`, `tests/unit/summary_benchmark/test_report.py`, `tests/unit/summary_benchmark/test_run.py`, `tests/unit/summary_benchmark/test_schemas.py`, `benchmarks/ocr/run.py`, `benchmarks/summaries/README.md`, `benchmarks/summaries/__init__.py`, `benchmarks/summaries/cases/.gitkeep`, `benchmarks/summaries/extractive.py`, + 3 autres
---

## Phase 4 — Cloud

### T-040 — Infrastructure GCP en Terraform ✅
Décrit toute l'infrastructure en Terraform : buckets, Firestore, Pub/Sub, Cloud Run et
Cloud Run Jobs, Scheduler, Secret Manager, Artifact Registry, Firebase, budget et alertes.
C'est l'humain qui lance `terraform apply` : le dépôt décrit, il ne déploie pas.

*Dossiers* — `infra/` (5) · `infra/modules/firestore/` (4) · `infra/modules/pubsub/` (3)

*Fichiers (37)* — `infra/README.md`, `infra/example.tfvars`, `infra/main.tf`, `infra/modules/artifact_registry/main.tf`, `infra/modules/artifact_registry/outputs.tf`, `infra/modules/artifact_registry/variables.tf`, `infra/modules/budget/main.tf`, `infra/modules/budget/outputs.tf`, `infra/modules/budget/variables.tf`, `infra/modules/firebase/main.tf`, `infra/modules/firebase/outputs.tf`, `infra/modules/firebase/variables.tf`, + 25 autres
### T-041 — Adaptateurs GCP : Cloud Storage, Firestore, Pub/Sub ✅
Implémente les adaptateurs GCP des ports `Storage`, `StateStore`, `UsageLedger` et
`EventPublisher`, avec URL signées et règles de sécurité. Le même noyau tourne donc en
local et sur GCP, sans ligne de code différente (GEN-11).

*Dossiers* — `src/delonghi/adapters/gcp/` (5) · `tests/unit/adapters/gcp/` (5) · `(racine)` (2)

*Fichiers (16)* — `src/delonghi/adapters/gcp/__init__.py`, `src/delonghi/adapters/gcp/firestore_ledger.py`, `src/delonghi/adapters/gcp/firestore_state.py`, `src/delonghi/adapters/gcp/pubsub.py`, `src/delonghi/adapters/gcp/storage.py`, `src/delonghi/core/errors.py`, `tests/contracts/conftest.py`, `tests/fakes/gcp.py`, `tests/integration/test_gcp_emulators.py`, `tests/unit/adapters/gcp/test_arch.py`, `tests/unit/adapters/gcp/test_firestore_ledger.py`, `tests/unit/adapters/gcp/test_firestore_state.py`, + 4 autres
### T-042 — API : authentification, rôles, quotas et documents ✅
Met en place l'API FastAPI : authentification Firebase, rôles cumulatifs, quotas, routes
publiques et routes des documents. Aucune route n'exécute une étape du pipeline dans le
cycle d'une requête (ARCH-06).

*Dossiers* — `tests/unit/api/` (14) · `src/delonghi/api/routes/` (6) · `src/delonghi/api/` (4)

*Fichiers (35)* — `src/delonghi/adapters/gcp/firestore_state.py`, `src/delonghi/adapters/gcp/storage.py`, `src/delonghi/adapters/local/state_store.py`, `src/delonghi/api/app.py`, `src/delonghi/api/auth.py`, `src/delonghi/api/errors.py`, `src/delonghi/api/permissions.py`, `src/delonghi/api/routes/__init__.py`, `src/delonghi/api/routes/admin_users.py`, `src/delonghi/api/routes/books.py`, `src/delonghi/api/routes/me.py`, `src/delonghi/api/routes/public.py`, + 23 autres
### T-043 — API : jobs, demandes, revue, validation et traduction ✅
Ajoute le lancement unitaire et par lot, les demandes des testeurs, la revue, la validation
individuelle et groupée, la relance, la traduction et la consultation du registre. L'API
publie des événements et laisse les workers travailler.

*Dossiers* — `tests/unit/api/` (13) · `src/delonghi/api/routes/` (12) · `src/delonghi/api/` (2)

*Fichiers (37)* — `src/delonghi/adapters/gcp/firestore_state.py`, `src/delonghi/adapters/local/schema.sql`, `src/delonghi/adapters/local/state_store.py`, `src/delonghi/api/app.py`, `src/delonghi/api/errors.py`, `src/delonghi/api/routes/admin_config.py`, `src/delonghi/api/routes/admin_dashboard.py`, `src/delonghi/api/routes/artifacts.py`, `src/delonghi/api/routes/batches.py`, `src/delonghi/api/routes/books.py`, `src/delonghi/api/routes/jobs.py`, `src/delonghi/api/routes/requests.py`, + 25 autres
### T-044 — Workers Cloud Run, images Docker, Scheduler et déploiement ✅
Construit les images `api` et `worker`, les points d'entrée des deux séquences, le
déclenchement par Scheduler et la chaîne de déploiement. Le déclenchement Pub/Sub a été
renvoyé à T-055 avec l'accord explicite de l'humain : un Cloud Run Job ne peut pas être la
cible directe d'un push Pub/Sub.

*Dossiers* — `tests/unit/worker/` (6) · `(racine)` (5) · `src/delonghi/worker/` (4)

*Fichiers (31)* — `src/delonghi/adapters/registry.py`, `src/delonghi/api/main.py`, `src/delonghi/core/errors.py`, `src/delonghi/worker/analysis.py`, `src/delonghi/worker/context.py`, `src/delonghi/worker/generation.py`, `src/delonghi/worker/resume.py`, `infra/main.tf`, `infra/modules/run/main.tf`, `infra/modules/run/variables.tf`, `infra/modules/scheduler/main.tf`, `scripts/preload_docling_models.py`, + 19 autres
### T-055 — Déclenchement Pub/Sub des workers et fidélité de la traduction à la demande ✅
Ferme la chaîne « événement publié → worker exécuté » en faisant consommer les événements
par les Cloud Run Jobs, et fait exécuter à la traduction à la demande ce qui a réellement
été demandé. Les paramètres d'une traduction ponctuelle vivent sur l'étape, de sorte qu'ils
survivent à un report en heures creuses (SCH-10).

*Dossiers* — `infra/` (3) · `infra/modules/pubsub/` (3) · `tests/unit/adapters/gcp/` (3)

*Fichiers (33)* — `src/delonghi/adapters/gcp/jobs.py`, `src/delonghi/adapters/gcp/storage.py`, `src/delonghi/api/app.py`, `src/delonghi/api/launcher.py`, `src/delonghi/api/main.py`, `src/delonghi/api/routes/internal.py`, `src/delonghi/api/routes/translations.py`, `src/delonghi/core/models/jobs.py`, `src/delonghi/core/orchestrator.py`, `src/delonghi/core/scheduling.py`, `src/delonghi/worker/context.py`, `src/delonghi/worker/generation.py`, + 21 autres
### T-056 — Statut d'un job jamais mis à jour ✅
`IngestionJob.status` était posé à `pending` à la création et ne bougeait plus jamais : la
route que le §12 décrit comme « statut d'un job » annonçait `pending` pour des documents
terminés depuis des semaines, et le filtre par statut ne pouvait que tout rendre ou rien.
Le statut est désormais **dérivé** des étapes par une seule fonction du noyau, de sorte que
deux sources d'avancement ne puissent pas se contredire.

*Dossiers* — `src/delonghi/core/` (5) · `tests/unit/api/` (2) · `tests/contracts/` (1)

*Fichiers (10)* — `src/delonghi/api/routes/jobs.py`, `src/delonghi/core/job_status.py`, `src/delonghi/core/orchestrator.py`, `src/delonghi/core/review_edits.py`, `src/delonghi/core/scheduling.py`, `src/delonghi/core/sequences.py`, `tests/contracts/test_state_store_contract.py`, `tests/unit/api/test_arch.py`, `tests/unit/api/test_jobs.py`, `tests/unit/test_sequences.py`
### T-057 — API : routes de lecture et d'édition des métadonnées du §12 ✅
Le §12 décrit 32 routes, l'API en implémentait 22, et les dix manquantes n'étaient
revendiquées par aucun ticket — six écrans butaient dessus. Ce ticket les livre, relevé au
démarrage de T-047.

*Dossiers* — `src/delonghi/api/routes/` (3) · `tests/unit/api/` (3) · `docs/tasks/` (3)

*Fichiers (14)* — `src/delonghi/api/app.py`, `src/delonghi/api/routes/admin_demo.py`, `src/delonghi/api/routes/content.py`, `src/delonghi/api/routes/metadata.py`, `src/delonghi/core/errors.py`, `web/src/api/schema.d.ts`, `tests/unit/api/test_arch.py`, `tests/unit/api/test_document_reads.py`, `tests/unit/api/test_operations.py`, `docs/plan/ROADMAP.md`, `docs/tasks/T-047.md`, `docs/tasks/T-048.md`, + 2 autres
### T-058 — Routes de révision, rectification de couverture et relance ciblée ✅
Livre les écritures de la revue : correction de TDM, plan révisé, changement de type de
document, rectification de couverture et relance ciblée. Point central corrigé ici : une
correction doit être écrite **là où l'étape suivante la lit**, et pas seulement dans
`Book`, sinon une relance travaille sur la version non corrigée.

*Dossiers* — `src/delonghi/api/routes/` (5) · `tests/unit/api/` (5) · `src/delonghi/core/` (4)

*Fichiers (25)* — `src/delonghi/api/app.py`, `src/delonghi/api/routes/cover.py`, `src/delonghi/api/routes/document_kind.py`, `src/delonghi/api/routes/steps.py`, `src/delonghi/api/routes/summary_plan.py`, `src/delonghi/api/routes/toc.py`, `src/delonghi/core/errors.py`, `src/delonghi/core/plan/invariants.py`, `src/delonghi/core/review_edits.py`, `src/delonghi/core/scheduling.py`, `src/delonghi/core/sequences.py`, `src/delonghi/core/steps/__init__.py`, + 13 autres
### T-054 — Découpage en tranches de pages pour P5 ✅
Permet à P5 d'extraire un document de plus de 300 pages par tranches plutôt qu'en une
passe, le seuil étant configurable. Les tranches sont fusionnées en mémoire puis écrites en
une fois : un échec ne laisse donc aucun artefact tronqué que les étapes suivantes liraient
comme un document complet.

*Dossiers* — `docs/adr/` (3) · `tests/unit/steps/` (2) · `tests/fakes/` (1)

*Fichiers (13)* — `src/delonghi/adapters/local/docling_extractor.py`, `src/delonghi/core/config.py`, `src/delonghi/core/ports/extractor.py`, `src/delonghi/core/steps/p5_extract.py`, `config/default.yaml`, `schemas/v1/config.schema.json`, `tests/fakes/infrastructure.py`, `tests/unit/steps/test_p5_extract.py`, `tests/unit/steps/test_p5_slices.py`, `docs/adr/ADR-027-port-extractor.md`, `docs/adr/ADR-033-extraction-par-tranches-de-pages.md`, `docs/adr/README.md`, + 1 autres
---

## Phase 5 — Front-end et vitrine

### T-045 — Front : socle, authentification, client API et i18n ✅
Crée l'application React (Vite, TypeScript, shadcn/ui, TanStack Query), la connexion
Google, le client généré depuis OpenAPI et l'internationalisation. Le client est généré, pas
écrit : aucun appel `fetch` à la main vers l'API (API-04).

*Dossiers* — `web/` (10) · `web/src/` (4) · `web/src/i18n/` (3)

*Fichiers (31)* — `web/src/App.tsx`, `web/src/api/client.ts`, `web/src/api/schema.d.ts`, `web/src/auth/AuthProvider.test.tsx`, `web/src/auth/AuthProvider.tsx`, `web/src/auth/firebase.ts`, `web/src/components/GeneratedBadge.test.tsx`, `web/src/components/GeneratedBadge.tsx`, `web/src/components/ui/badge.tsx`, `web/src/components/ui/button.tsx`, `web/src/i18n/fr.json`, `web/src/i18n/i18n.test.tsx`, + 19 autres
### T-046 — Bibliothèque, lecteur et éléments de page ✅
Développe la bibliothèque et le lecteur côte à côte — PDF et contenu extrait synchronisés
par page — avec le panneau latéral et les éléments de page. Le contenu arabe ou mixte
s'affiche avec `dir="auto"` (NFR-ML-04).

*Dossiers* — `web/` (5) · `web/src/components/reader/` (5) · `web/src/api/` (4)

*Fichiers (29)* — `web/src/App.tsx`, `web/src/api/artifactFiles.test.tsx`, `web/src/api/artifactFiles.ts`, `web/src/api/artifacts.d.ts`, `web/src/api/books.ts`, `web/src/components/Text.test.tsx`, `web/src/components/Text.tsx`, `web/src/components/reader/PageElements.test.tsx`, `web/src/components/reader/PageElements.tsx`, `web/src/components/reader/PdfPane.tsx`, `web/src/components/reader/SidePanel.tsx`, `web/src/components/reader/TextPane.tsx`, + 17 autres
### T-047 — Fiche document, couverture, traduction et profils ✅
Développe la fiche du document (métadonnées éditables avec provenance et confiance,
registre de consommation), l'écran de couverture, celui de traduction et la gestion des
profils. Un refus de l'API y devient visible, avec son code, au lieu d'être un clic sans
effet.

*Dossiers* — `web/src/pages/` (8) · `src/delonghi/core/` (3) · `web/src/api/` (3)

*Fichiers (28)* — `src/delonghi/api/routes/cover.py`, `src/delonghi/api/routes/uploads.py`, `src/delonghi/core/cover_ops.py`, `src/delonghi/core/isbn.py`, `src/delonghi/core/paths.py`, `web/src/api/artifactFiles.ts`, `web/src/api/artifacts.d.ts`, `web/src/api/documents.ts`, `web/src/i18n/fr.json`, `web/src/lib/glossaryCsv.test.ts`, `web/src/lib/glossaryCsv.ts`, `web/src/pages/Book.test.tsx`, + 16 autres
### T-048 — Revue : TDM, plan de résumés et validation groupée ✅
Développe la correction de TDM avec les images des pages à côté de la saisie, l'éditeur de
plan et l'écran de revue. Un défaut sérieux y a été corrigé : l'état des éditeurs se
resynchronise sur le contenu, sinon « Enregistrer » écrasait un plan reconstruit entre-temps.

*Dossiers* — `tests/unit/api/` (3) · `web/src/components/toc/` (2) · `web/src/components/plan/` (2)

*Fichiers (19)* — `src/delonghi/api/routes/review.py`, `src/delonghi/core/review_edits.py`, `web/src/api/review.ts`, `web/src/api/schema.d.ts`, `web/src/components/plan/PlanEditor.test.tsx`, `web/src/components/plan/PlanEditor.tsx`, `web/src/components/toc/TocEditor.test.tsx`, `web/src/components/toc/TocEditor.tsx`, `web/src/i18n/fr.json`, `web/src/pages/Review.test.tsx`, `web/src/pages/Review.tsx`, `web/src/routes.tsx`, + 7 autres
### T-049 — Nouvelle ingestion et suivi des jobs ✅
Développe l'écran de dépôt — simple ou multiple, presets, panneau de configuration généré
depuis le JSON Schema — et le suivi des jobs. L'état du document et le statut du job y sont
affichés côte à côte : l'un dit que la machine a fini, l'autre qu'un humain doit agir.

*Dossiers* — `web/src/pages/` (4) · `web/src/api/` (3) · `web/` (3)

*Fichiers (19)* — `web/src/api/books.ts`, `web/src/api/ingestion.ts`, `web/src/api/jobs.ts`, `web/src/components/config-form/ConfigForm.test.tsx`, `web/src/components/config-form/ConfigForm.tsx`, `web/src/i18n/fr.json`, `web/src/lib/roles.ts`, `web/src/pages/Jobs.test.tsx`, `web/src/pages/Jobs.tsx`, `web/src/pages/NewIngestion.test.tsx`, `web/src/pages/NewIngestion.tsx`, `web/src/routes.tsx`, + 7 autres
### T-050 — Administration, tableau de bord et journaux ✅
Développe les cinq volets de l'administration et le tableau de bord, et uniformise les
journaux en JSON portant document, version, job et étape. L'indicateur « pages en repli
vision », longtemps déclaré incalculable, l'était : le drapeau existait par page depuis P5.

*Dossiers* — `web/src/pages/admin/` (10) · `src/delonghi/worker/` (4) · `src/delonghi/core/` (3)

*Fichiers (35)* — `src/delonghi/api/main.py`, `src/delonghi/api/routes/admin_dashboard.py`, `src/delonghi/api/routes/internal.py`, `src/delonghi/cli/main.py`, `src/delonghi/core/logging.py`, `src/delonghi/core/orchestrator.py`, `src/delonghi/core/review.py`, `src/delonghi/worker/analysis.py`, `src/delonghi/worker/context.py`, `src/delonghi/worker/generation.py`, `src/delonghi/worker/resume.py`, `web/src/api/admin.ts`, + 23 autres
### T-060 — Revue groupée d'un batch ✅
Implémente les deux routes de lecture des lots ajoutées au §12 (SEQ-13) puis l'écran de
revue groupée. Sans elles, un `batch_id` n'était retrouvable nulle part et la validation
groupée restait inatteignable, bien que sa route existe.

*Dossiers* — `web/src/pages/` (5) · `web/src/api/` (2) · `web/src/i18n/` (1)

*Fichiers (14)* — `src/delonghi/api/routes/batches.py`, `web/src/api/batches.ts`, `web/src/api/schema.d.ts`, `web/src/i18n/fr.json`, `web/src/lib/documentState.ts`, `web/src/pages/BatchReview.test.tsx`, `web/src/pages/BatchReview.tsx`, `web/src/pages/Batches.test.tsx`, `web/src/pages/Batches.tsx`, `web/src/pages/Library.tsx`, `web/src/routes.tsx`, `tests/unit/api/test_batches.py`, + 2 autres
### T-059 — Front : actions conditionnées au rôle et au propriétaire ✅
Fait en sorte que les écrans ne proposent que les écritures que l'API accepterait, selon le
rôle et le propriétaire de l'objet affiché. Ce sont des gardes d'interface et non de
sécurité : le serveur reste l'autorité, et le bandeau d'échec reste affiché quand il refuse.

*Dossiers* — `web/src/pages/` (8) · `web/src/` (2) · `docs/tasks/` (1)

*Fichiers (13)* — `web/src/pages/Book.test.tsx`, `web/src/pages/Book.tsx`, `web/src/pages/Cover.test.tsx`, `web/src/pages/Cover.tsx`, `web/src/pages/TranslationProfiles.test.tsx`, `web/src/pages/TranslationProfiles.tsx`, `web/src/pages/Translations.test.tsx`, `web/src/pages/Translations.tsx`, `web/src/routes.test.tsx`, `web/src/routes.tsx`, `tests/unit/web/test_role_aware_actions.py`, `docs/plan/ROADMAP.md`, + 1 autres
### T-062 — Réglages par défaut relisibles ✅
`PUT /admin/config` remplace le fragment de configuration par défaut, et aucune route ne le
rendait : le formulaire ne pouvait pas se préremplir, donc tout réglage non resaisi était
effacé. La route sert désormais le fragment enregistré, et un enregistrement sans
modification réécrit le même.

*Dossiers* — `web/src/pages/admin/` (2) · `web/src/components/config-form/` (2) · `web/src/i18n/` (1)

*Fichiers (11)* — `src/delonghi/api/routes/admin_config.py`, `web/src/api/schema.d.ts`, `web/src/components/config-form/ConfigForm.test.tsx`, `web/src/components/config-form/ConfigForm.tsx`, `web/src/i18n/fr.json`, `web/src/pages/admin/Config.test.tsx`, `web/src/pages/admin/Config.tsx`, `web/src/routes.tsx`, `tests/unit/api/test_admin_config.py`, `tests/unit/web/test_admin.py`, `web/openapi.json`
### T-063 — Relance d'étape offerte à tous les rôles ✅
Le suivi des jobs offrait « Relancer » sur chaque étape à tous les rôles, alors que la route
exige le rôle `oneshot` et le document de l'appelant. Une relance dépense des appels de
modèle : la proposer à qui ne peut pas la faire promettait une dépense refusée.

*Dossiers* — `web/src/pages/` (2) · `web/src/` (1) · `tests/unit/web/` (1)

*Fichiers (4)* — `web/src/pages/Jobs.test.tsx`, `web/src/pages/Jobs.tsx`, `web/src/routes.tsx`, `tests/unit/web/test_role_aware_actions.py`
### T-061 — Découvrabilité des jobs et navigation ✅
Donne une entrée à chaque écran livré sans lien, puis ajoute `GET /books/{slug}/jobs`
(SEQ-16, tranché par `/spec-change` en v1.20.0) et le lien depuis la fiche du document
vers le suivi de son job le plus récent. Le regroupement des étapes par séquence reste
hors périmètre, faute de décision.

*Dossiers* — `web/src/pages/` (4) · `web/src/` (3) · `web/src/api/` (2)

*Fichiers (12)* — `src/delonghi/api/routes/jobs.py`, `web/src/api/jobs.ts`, `web/src/api/schema.d.ts`, `web/src/App.tsx`, `web/src/i18n/fr.json`, `web/src/pages/Book.tsx`, `web/src/pages/Library.tsx`, `web/src/pages/admin/AdminNav.tsx`, `web/src/routes.tsx`, `web/openapi.json`, `tests/unit/api/test_jobs.py`, `tests/unit/web/test_navigation.py`, + 3 autres
### T-064 — Lecteur de démonstration servi par les JSON statiques ✅
Monte `/demo/books/:slug`, qui lit ses artefacts sous `/demo/files/…` sans jamais passer
par le client API généré (UI-03, NFR-03) — la garde de `tests/unit/web/test_home.py` la
couvre sans être modifiée. Un document partiellement publié reste lisible ; aucune action
d'écriture n'est offerte (ROLE-12).

*Dossiers* — `web/src/demo/` (2) · `web/src/` (2) · `tests/unit/web/` (2)

*Fichiers (6)* — `web/src/demo/reader.ts`, `web/src/routes.tsx`, `web/src/demo/reader.test.ts`, `web/src/routes.demo.test.tsx`, `tests/unit/web/_front.py`, `tests/unit/web/test_demo_reader.py`
---

## Ouverts : en attente d'une décision ou d'une donnée humaine

### T-031 — Benchmark OCR ⏸ *en cours*
L'outillage est construit et testé — CER, WER, rapport, temps et coût par page et par
moteur — mais le corpus manque : il faut une vingtaine de pages difficiles avec leurs
transcriptions de référence. Il avait été décidé de ne pas clore le ticket avant que le
test `live` ait réellement tourné.

*Dossiers* — `benchmarks/ocr/` (5) · `tests/unit/ocr_benchmark/` (3) · `benchmarks/` (1)

*Fichiers (10)* — `tests/unit/ocr_benchmark/test_ocr_metrics.py`, `tests/unit/ocr_benchmark/test_ocr_report.py`, `tests/unit/ocr_benchmark/test_ocr_run.py`, `benchmarks/__init__.py`, `benchmarks/ocr/README.md`, `benchmarks/ocr/__init__.py`, `benchmarks/ocr/metrics.py`, `benchmarks/ocr/pages/.gitkeep`, `benchmarks/ocr/report.py`, `benchmarks/ocr/run.py`
### T-053 — Révision de P0-07 / P0-03 et du corpus de référence ⛔ *bloqué*
Atteindre le critère d'acceptation de P0 demande trois décisions de spécification puis un
`/spec-change`, trois PDF de corpus à remplacer, deux fichiers de vérité de référence et
des exécutions `live`. Les trois `xfail` actuels décrivent fidèlement l'écart entre la spec
et la réalité : les lever sans réviser la spec serait truquer le corpus.

*Fichiers* — aucun commit : ticket non commencé. Périmètre prévu dans son ticket (`tests/golden/`, le corpus, et selon la décision `src/delonghi/core/steps/p0_ingest.py`).
### T-051 — Démonstration statique, accueil public et vitrine ⛔ *bloqué*
L'export statique, l'accueil public, le chargement du catalogue, les gardes GEN-03/04/05
et le lecteur (T-064) sont livrés ; les deux URL de la vitrine sont renseignées. OPEN-03
est tranché (trois documents du domaine public retenus, v1.20.1) mais **pas encore
déposés** : le catalogue public reste vide tant qu'aucun des trois n'est ingéré et marqué
`is_demo`. NFR-10 (LCP < 2 s mesuré par Lighthouse) demande en plus un job de CI Node et un
document réel à mesurer : ce n'est pas du code applicatif.

*Dossiers* — `src/delonghi/api/routes/` (2) · `tests/unit/web/` (2) · `web/src/` (2)

*Fichiers (16)* — `src/delonghi/api/routes/books.py`, `src/delonghi/api/routes/public.py`, `src/delonghi/core/visibility.py`, `web/src/demo/catalog.ts`, `web/src/i18n/fr.json`, `web/src/pages/Home.test.tsx`, `web/src/pages/Home.tsx`, `web/src/routes.tsx`, `web/src/site.ts`, `scripts/build_demo.py`, `tests/unit/api/test_arch.py`, `tests/unit/test_build_demo.py`, + 4 autres
---

## Ce qui attend l'humain, tous tickets confondus

| Attendu | Bloque |
|---|---|
| Déposer les trois documents de démonstration retenus par OPEN-03 (ingestion, puis `POST /admin/books/{slug}/demo`) | T-051 : le catalogue public reste vide sans eux |
| Un corpus de pages difficiles et leurs transcriptions | T-031 |
| Les décisions de spécification sur P0-07 et P0-03, et un corpus conforme | T-053 |
| Un job de CI Node pour Lighthouse | NFR-10 (T-051) |
| `git push`, `terraform apply`, `gcloud … deploy` | le déploiement, par convention du projet |

