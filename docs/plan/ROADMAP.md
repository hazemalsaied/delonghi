# Roadmap

53 tickets répartis en 6 phases. Chaque phase se termine par un livrable démontrable. L'ordre ci-dessous respecte les dépendances ; `/next-ticket` indique le prochain ticket disponible.

| Phase | Livrable | Tickets | Estimation |
|-------|----------|---------|-----------:|
| 0 — Fondations | `delonghi --help`, CI verte, socle testé (ports, orchestrateur, registre, traceur, fournisseurs) | T-001 à T-014 | 57 h |
| 1 — Pages liminaires | Couverture, métadonnées et brouillon de TDM produits en local | T-015 à T-023 | 35 h |
| 2 — Contenu, structure et séquence A | Séquence A complète en local, revue et validation en CLI | T-024 à T-030 | 33 h |
| 3 — Génération (séquence B) | Pipeline complet en local (A + B), exports dont TEI, heures creuses, évaluation | T-032 à T-039 | 37 h |
| 4 — Cloud | Pipeline sur GCP, API et workers déployables | T-040 à T-044, T-054 à T-058 | 53 h |
| 5 — Front-end et vitrine | Interface web et démonstration publique pour le CV | T-045 à T-051 | 37 h |

**Total estimé : 243 h.**

## Phase 0 — Fondations

Livrable : `delonghi --help`, CI verte, socle testé (ports, orchestrateur, registre, traceur, fournisseurs).

| Ticket | Titre | Dépend de | Estimation |
|--------|-------|-----------|-----------:|
| [T-001](../tasks/T-001.md) | Échafaudage du dépôt Python et CI | — | 4 h |
| [T-002](../tasks/T-002.md) | Modèles de données Pydantic et JSON Schema | T-001 | 5 h |
| [T-003](../tasks/T-003.md) | Configuration du pipeline et presets | T-002 | 3 h |
| [T-004](../tasks/T-004.md) | Ports et faux adaptateurs | T-002 | 4 h |
| [T-005](../tasks/T-005.md) | Chemins d'artefacts et slug | T-004 | 3 h |
| [T-006](../tasks/T-006.md) | Adaptateurs locaux : système de fichiers et SQLite | T-004, T-005 | 4 h |
| [T-007](../tasks/T-007.md) | Contrat d'étape et orchestrateur | T-004, T-006, T-003 | 5 h |
| [T-008](../tasks/T-008.md) | Séquences A et B et états du document | T-007 | 4 h |
| [T-009](../tasks/T-009.md) | Registre de consommation et grille tarifaire | T-004, T-003 | 4 h |
| [T-010](../tasks/T-010.md) | Traceur : NoopTracer et LangfuseTracer | T-004, T-009 | 4 h |
| [T-011](../tasks/T-011.md) | Fournisseur DeepSeek (LLMProvider) | T-009, T-010, T-007 | 5 h |
| [T-012](../tasks/T-012.md) | Fournisseur Vertex AI (vision, Gemini en option) | T-011 | 4 h |
| [T-052](../tasks/T-052.md) | Fournisseur Claude via Vertex AI (optionnel) | T-012 | 3 h |
| [T-013](../tasks/T-013.md) | CLI : socle et commandes de consultation | T-006, T-009 | 4 h |
| [T-014](../tasks/T-014.md) | Corpus de référence, cassettes, tests golden et traçabilité | T-001 | 4 h |

## Phase 1 — Pages liminaires

Livrable : Couverture, métadonnées et brouillon de TDM produits en local.

| Ticket | Titre | Dépend de | Estimation |
|--------|-------|-----------|-----------:|
| [T-015](../tasks/T-015.md) | Normalisation du texte et systèmes de numérotation | T-002 | 3 h |
| [T-016](../tasks/T-016.md) | P0 — Ingestion et diagnostic | T-005, T-007 | 4 h |
| ~~[T-053](../tasks/T-053.md)~~ | ~~Révision de P0-07 / P0-03 et du corpus de référence~~ — annulé (QA-04/05 supprimées, v1.23.0) | T-016 | — |
| [T-066](../tasks/T-066.md) | P0 — Visibilité de la couche texte et exclusion des pages blanches | T-016 | 3 h |
| [T-017](../tasks/T-017.md) | P1 — Descripteurs de pages, OCR basse résolution et vignettes | T-016, T-012 | 4 h |
| [T-018](../tasks/T-018.md) | P1 — Classification des pages par LLM | T-017, T-011 | 4 h |
| [T-019](../tasks/T-019.md) | P2 — Couverture et rectifications | T-018 | 4 h |
| [T-020](../tasks/T-020.md) | P3 — Métadonnées explicites, ISBN et OpenLibrary | T-018 | 5 h |
| [T-021](../tasks/T-021.md) | Type de document : livre ou article | T-020, T-008 | 3 h |
| [T-022](../tasks/T-022.md) | P4 — Brouillon de TDM : signets et méthode textuelle | T-018, T-015, T-021 | 5 h |
| [T-023](../tasks/T-023.md) | P4 — Méthode visuelle de lecture de la TDM | T-022, T-012 | 3 h |

## Phase 2 — Contenu, structure et séquence A

Livrable : Séquence A complète en local, revue et validation en CLI.

| Ticket | Titre | Dépend de | Estimation |
|--------|-------|-----------|-----------:|
| [T-024](../tasks/T-024.md) | P5 — Extraction du contenu avec Docling et Tesseract | T-016, T-017, T-015 | 6 h |
| [T-025](../tasks/T-025.md) | P5 — Notes, images, tableaux et figures | T-024 | 5 h |
| [T-026](../tasks/T-026.md) | P5 — Repli vision optionnel | T-024, T-012 | 3 h |
| [T-027](../tasks/T-027.md) | P6 — Vérification de la TDM | T-022, T-024 | 6 h |
| [T-028](../tasks/T-028.md) | P7 — Structure du document | T-027 | 4 h |
| [T-029](../tasks/T-029.md) | P8 — Plan de résumés | T-028, T-011 | 5 h |
| [T-030](../tasks/T-030.md) | CLI : séquence A, revue et validation en local | T-029, T-013, T-008 | 4 h |
| ~~[T-031](../tasks/T-031.md)~~ | ~~Benchmark OCR~~ — annulé (QA-08 supprimée, v1.22.0) | T-024, T-026 | — |
| [T-065](../tasks/T-065.md) | Une étape `review` retient le job et bloque la séquence A | T-056 | 2 h |

## Phase 3 — Génération (séquence B)

Livrable : Pipeline complet en local (A + B), exports dont TEI, heures creuses, évaluation.

| Ticket | Titre | Dépend de | Estimation |
|--------|-------|-----------|-----------:|
| [T-032](../tasks/T-032.md) | P9 — Résumés map-reduce | T-029 | 6 h |
| [T-033](../tasks/T-033.md) | P10 — Métadonnées thématiques | T-032 | 3 h |
| [T-034](../tasks/T-034.md) | P11 — Traduction pour l'index et profils de traduction | T-033 | 6 h |
| [T-035](../tasks/T-035.md) | P12 — Chunking | T-028, T-029 | 4 h |
| [T-036](../tasks/T-036.md) | P13 — Exports JSON, JSONL, Markdown et événements | T-034, T-035 | 4 h |
| [T-037](../tasks/T-037.md) | P13 — Export XML TEI | T-036, T-025 | 5 h |
| [T-038](../tasks/T-038.md) | Planification aux heures creuses et commande generate | T-009, T-030, T-036 | 5 h |
| [T-039](../tasks/T-039.md) | Évaluation des résumés et jeux de données Langfuse | T-032, T-010 | 4 h |

## Phase 4 — Cloud

Livrable : Pipeline sur GCP, API et workers déployables.

| Ticket | Titre | Dépend de | Estimation |
|--------|-------|-----------|-----------:|
| [T-040](../tasks/T-040.md) | Infrastructure GCP en Terraform | T-001 | 6 h |
| [T-041](../tasks/T-041.md) | Adaptateurs GCP : Cloud Storage, Firestore, Pub/Sub | T-006, T-036 | 5 h |
| [T-042](../tasks/T-042.md) | API : authentification, rôles, quotas et documents | T-041 | 6 h |
| [T-043](../tasks/T-043.md) | API : jobs, demandes, revue, validation et traduction | T-042, T-030 | 5 h |
| [T-044](../tasks/T-044.md) | Workers Cloud Run, images Docker, Scheduler et déploiement | T-040, T-043, T-038 | 6 h |
| [T-054](../tasks/T-054.md) | Découpage en tranches de pages pour P5 (> 300 pages) | T-044 | 4 h |
| [T-055](../tasks/T-055.md) | Déclenchement Pub/Sub des workers et fidélité de la traduction | T-044 | 6 h |
| [T-056](../tasks/T-056.md) | Statut d'un job jamais mis à jour (`GET /jobs/{id}`) | T-044 | 3 h |
| [T-057](../tasks/T-057.md) | API : routes de lecture et d'édition des métadonnées du §12 | T-043 | 4 h |
| [T-058](../tasks/T-058.md) | Routes de révision, rectification de couverture et relance ciblée | T-057, T-055 | 8 h |

## Phase 5 — Front-end et vitrine

Livrable : Interface web et démonstration publique pour le CV.

| Ticket | Titre | Dépend de | Estimation |
|--------|-------|-----------|-----------:|
| [T-045](../tasks/T-045.md) | Front : socle, authentification, client API et i18n | T-042 | 4 h |
| [T-046](../tasks/T-046.md) | Bibliothèque, lecteur et éléments de page | T-045 | 6 h |
| [T-047](../tasks/T-047.md) | Fiche document, couverture, traduction et profils | T-046, T-058 | 6 h |
| [T-048](../tasks/T-048.md) | Revue : TDM, plan de résumés et validation groupée | T-047, T-058 | 6 h |
| [T-049](../tasks/T-049.md) | Nouvelle ingestion et suivi des jobs | T-045, T-043 | 5 h |
| [T-050](../tasks/T-050.md) | Administration, tableau de bord et journaux | T-049, T-044 | 5 h |
| [T-051](../tasks/T-051.md) | Démonstration statique, accueil public et vitrine | T-046 | 5 h |
| [T-059](../tasks/T-059.md) | Front : actions conditionnées au rôle et au propriétaire | T-047 | 3 h |
| [T-060](../tasks/T-060.md) | Revue groupée d'un batch | T-048 | 3 h |
| [T-061](../tasks/T-061.md) | Découvrabilité des jobs et navigation (fait : route §12 livrée, SEQ-16) | T-049 | 3 h |
| [T-062](../tasks/T-062.md) | Réglages par défaut relisibles (plus d'effacement silencieux) | T-050 | 2 h |
| [T-063](../tasks/T-063.md) | Relance d'étape conditionnée au rôle et au propriétaire | T-059 | 1 h |
| [T-064](../tasks/T-064.md) | Lecteur de démonstration statique (débloqué : OPEN-03 tranché) | T-051 | 3 h |

## Points ouverts bloquants

- **OPEN-06** (identifiants et tarifs DeepSeek) à vérifier avant le ticket du registre de consommation.
- Le **corpus de référence** (`tests/corpus/README.md`) doit être fourni avant la phase 1 pour les tests golden.
