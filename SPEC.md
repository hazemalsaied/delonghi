# Delonghi — Spécification fonctionnelle et technique

| Champ | Valeur |
|-------|--------|
| Document | `SPEC.md` |
| Version | 1.22.0 |
| Statut | Référence pour le développement |
| Date | 2026-12-15 |
| Auteur | Hazem AL SAIED |
| Document de conception associé | `docs/design/specification-pedagogique-v1.0.md` (rationale des choix) |
| Nom du projet | « Delonghi » (nom de code, à remplacer avant publication publique, voir OPEN-02) |

---

## 0. Conventions

### 0.1 Niveaux d'exigence

Les termes suivants ont une valeur normative :

| Terme | Signification |
|-------|---------------|
| **DOIT** / **NE DOIT PAS** | Exigence obligatoire de la V1 |
| **DEVRAIT** / **NE DEVRAIT PAS** | Recommandé. Un écart doit être justifié dans un ADR |
| **PEUT** | Optionnel |

### 0.2 Identifiants

Chaque exigence porte un identifiant unique et stable, de la forme `{DOMAINE}-{NN}` (par exemple `TOC-07`). Les identifiants :

- NE DOIVENT PAS être réutilisés après suppression d'une exigence ;
- DOIVENT être cités dans les tickets, les messages de commit concernés et les docstrings des tests qui les vérifient (`"""Vérifie TOC-07."""`).

| Préfixe | Domaine |
|---------|---------|
| GEN | Exigences générales |
| ROLE | Rôles et permissions |
| ARCH | Architecture |
| NAM | Nommage et stockage des artefacts |
| STEP | Contrat commun des étapes |
| SEQ | Séquences du pipeline et validation humaine |
| P0 … P13 | Étapes du pipeline |
| USE | Registre de consommation (T1) |
| SCH | Planification aux heures creuses (T2) |
| CFG | Configuration |
| CLI | Interface en ligne de commande |
| API | API REST |
| EVT | Événements |
| DATA | Modèle de données |
| UI | Front-end |
| AI | Fournisseurs de modèles |
| OBS | Observabilité des appels aux modèles (Langfuse) |
| INF | Infrastructure et déploiement |
| NFR | Exigences non fonctionnelles |
| QA | Qualité et tests |
| DEC | Décisions d'architecture |
| OPEN | Points ouverts |

### 0.3 Versionnement de ce document

- Version **majeure** : modification incompatible du contrat de données, de la CLI ou de l'API.
- Version **mineure** : ajout d'exigences.
- Version **corrective** : clarification sans changement de comportement.

Toute modification DOIT être consignée au §22.

---

## 1. Objet et périmètre

### 1.1 Objet

Delonghi est une application d'ingestion de documents PDF (principalement des livres) qui produit, pour chaque document, des données structurées : couverture, métadonnées explicites et implicites, table des matières vérifiée, structure hiérarchique, contenu extrait, résumés, traductions, chunks et exports.

Delonghi constitue la brique d'ingestion d'une future plateforme sociale de communautés thématiques. Cette plateforme est hors périmètre.

### 1.2 Modes d'exécution

| Mode | Description |
|------|-------------|
| **One Shot** | Ingestion d'un seul document |
| **Batch** | Ingestion de plusieurs documents avec une configuration commune |
| **Local** | Exécution du pipeline en ligne de commande, sans infrastructure cloud pour le stockage et l'état |
| **Cloud** | Exécution sur GCP, pilotée par l'API et l'interface web |

Le pipeline est découpé en deux séquences, séparées par une validation humaine (§5.3) :

| Séquence | Étapes | Objet |
|----------|--------|-------|
| **A — Analyse** | P0 à P8 | Lecture du document, métadonnées, TDM, contenu, structure, plan de résumés |
| **B — Génération** | P9 à P13 | Résumés, métadonnées implicites, traductions, chunks, exports |

### 1.3 Dans le périmètre (V1)

- Pipeline P0 à P13, registre de consommation (T1), planification aux heures creuses (T2).
- CLI, API REST, worker, interface web React.
- Langues : français, anglais, arabe.
- Déploiement sur GCP.

### 1.4 Hors périmètre (V1)

| ID | Exclusion |
|----|-----------|
| GEN-01 | Le système NE DOIT PAS calculer d'embeddings ni construire d'index (vectoriel ou plein texte). |
| GEN-02 | Le système NE DOIT PAS traduire le texte intégral d'un document. |
| GEN-03 | Le système NE DOIT PAS extraire de citations ni produire de contenu destiné au réseau social. |
| GEN-04 | L'interface NE DOIT PAS proposer de recherche dans le contenu des documents (seulement des filtres sur les métadonnées). |
| GEN-05 | Le système NE DOIT PAS gérer la numérisation de documents papier. |
| GEN-06 | Le projet NE DOIT PAS être publié comme bibliothèque Python. Il est distribué sous forme de dépôt exécutable et d'images Docker. |

---

## 2. Exigences générales

| ID | Exigence |
|----|----------|
| GEN-10 | Le pipeline complet DOIT pouvoir être exécuté en local par la CLI, avec un stockage sur le système de fichiers et un état en SQLite. |
| GEN-11 | Les appels aux modèles (LLM, vision) DOIVENT être identiques en mode local et en mode cloud. |
| GEN-12 | Chaque étape du pipeline DOIT pouvoir être exécutée isolément à partir des artefacts des étapes précédentes. |
| GEN-13 | Tout artefact intermédiaire DOIT être conservé, sous le nommage défini au §6. |
| GEN-14 | Toute information produite DOIT porter sa provenance (`extracted`, `external`, `generated`, `manual`) et, quand c'est pertinent, un score de confiance entre 0 et 1. |
| GEN-15 | Une valeur de provenance `manual` NE DOIT PAS être écrasée par une exécution automatique. |
| GEN-16 | Tout appel à un modèle DOIT être enregistré dans le registre de consommation (§8). |
| GEN-17 | Tout contenu généré par un modèle DOIT être étiqueté comme tel (`generated_by: {provider, model, prompt_version}`) dans les données et les exports. |
| GEN-18 | Les résumés DOIVENT être rédigés dans la langue principale du document. |
| GEN-19 | Les fournisseurs DeepSeek DOIVENT être utilisés par défaut pour les modèles de langage et l'OCR de repli. Les autres fournisseurs sont optionnels. |

---

## 3. Rôles et permissions

### 3.1 Rôles

| ID | Rôle | Définition |
|----|------|------------|
| ROLE-01 | `viewer` | Accès anonyme en lecture seule aux documents de démonstration. |
| ROLE-02 | `tester` | Utilisateur authentifié. Ses demandes d'ingestion DOIVENT être validées par un `admin` avant exécution. Rôle attribué par défaut à tout nouvel inscrit. |
| ROLE-03 | `oneshot` | Peut lancer directement des ingestions One Shot. |
| ROLE-04 | `batch` | Peut lancer des ingestions One Shot et Batch. |
| ROLE-05 | `admin` | Droits de `batch`, plus la gestion des utilisateurs, des demandes, des configurations par défaut et des profils de traduction partagés. |

| ID | Exigence |
|----|----------|
| ROLE-10 | Les rôles DOIVENT être cumulatifs dans l'ordre `viewer < tester < oneshot < batch < admin`. |
| ROLE-11 | L'authentification DOIT se faire par Google Sign-In (Firebase Authentication). |
| ROLE-12 | Le rôle `viewer` NE DOIT PAS nécessiter d'authentification. |
| ROLE-13 | Un utilisateur NE DOIT accéder qu'à ses propres documents et aux documents de démonstration, sauf s'il est `admin`. |
| ROLE-14 | Des quotas par rôle DOIVENT être configurables par l'`admin` : demandes en attente, pages par mois, coût par mois. |
| ROLE-15 | Une action qui dépasserait un quota DOIT être refusée avec un message explicite. |

### 3.2 Matrice des permissions

| Action | viewer | tester | oneshot | batch | admin |
|--------|:------:|:------:|:-------:|:-----:|:-----:|
| Consulter les documents de démonstration | ✓ | ✓ | ✓ | ✓ | ✓ |
| Consulter ses documents | — | ✓ | ✓ | ✓ | ✓ |
| Soumettre une demande d'ingestion (soumise à validation) | — | ✓ | ✓ | ✓ | ✓ |
| Lancer une ingestion One Shot | — | — | ✓ | ✓ | ✓ |
| Lancer une ingestion Batch | — | — | — | ✓ | ✓ |
| Modifier métadonnées, couverture, TDM, plan de résumés de ses documents | — | ✓ | ✓ | ✓ | ✓ |
| Relancer une étape sur ses documents | — | — | ✓ | ✓ | ✓ |
| Lancer la traduction des résumés d'un nœud | — | — | ✓ | ✓ | ✓ |
| Gérer ses profils de traduction | — | — | ✓ | ✓ | ✓ |
| Consulter le registre de consommation de ses documents | — | ✓ | ✓ | ✓ | ✓ |
| Valider ou refuser une demande | — | — | — | — | ✓ |
| Gérer utilisateurs, rôles et quotas | — | — | — | — | ✓ |
| Gérer configurations par défaut et profils partagés | — | — | — | — | ✓ |
| Marquer un document comme démonstration | — | — | — | — | ✓ |

---

## 4. Architecture

### 4.1 Composants

| ID | Composant | Description |
|----|-----------|-------------|
| ARCH-01 | `delonghi.core` | Noyau métier : étapes du pipeline, modèles de données, ports. NE DOIT importer aucune bibliothèque GCP. |
| ARCH-02 | `delonghi.adapters.local` | Adaptateurs locaux (système de fichiers, SQLite). |
| ARCH-03 | `delonghi.adapters.gcp` | Adaptateurs GCP (Cloud Storage, Firestore, Pub/Sub). |
| ARCH-04 | `delonghi.adapters.providers` | Adaptateurs des fournisseurs de modèles et de métadonnées (DeepSeek, Vertex AI, OpenLibrary). Partagés entre local et cloud. |
| ARCH-05 | `delonghi.cli` | CLI Typer. |
| ARCH-06 | `delonghi.api` | API FastAPI. NE DOIT PAS exécuter d'étape du pipeline dans le cycle d'une requête HTTP. |
| ARCH-07 | `delonghi.worker` | Point d'entrée des Cloud Run Jobs. Exécute le noyau avec les adaptateurs GCP. |
| ARCH-08 | `web/` | Front-end React + TypeScript. |
| ARCH-09 | `infra/` | Infrastructure Terraform. |

### 4.2 Ports

Le noyau DOIT accéder aux services externes exclusivement par les ports suivants (protocoles Python typés) :

| ID | Port | Responsabilité | Adaptateur local | Adaptateur cloud |
|----|------|----------------|------------------|------------------|
| ARCH-20 | `Storage` | Lecture et écriture d'artefacts par chemin logique | Système de fichiers (`./runs/`) | Cloud Storage |
| ARCH-21 | `StateStore` | État des documents, jobs, étapes, demandes, utilisateurs | SQLite | Firestore |
| ARCH-22 | `LLMProvider` | Complétion de texte avec sortie structurée (schéma JSON) | DeepSeek, Gemini, Claude | Identique |
| ARCH-23 | `VisionProvider` | Analyse d'images de pages (OCR, reproduction de TDM, classement) | DeepSeek-V4.1-Flash (Vertex AI), Gemini | Identique |
| ARCH-24 | `OcrEngine` | OCR classique | Tesseract | Tesseract (image Docker) |
| ARCH-25 | `MetadataSource` | Métadonnées bibliographiques externes | OpenLibrary, Google Books | Identique |
| ARCH-26 | `UsageLedger` | Enregistrement des appels aux modèles | SQLite | Firestore |
| ARCH-27 | `Clock` | Heure courante (pour T2 et les tests) | Horloge système | Horloge système |
| ARCH-28 | `EventPublisher` | Publication d'événements | Journal local (no-op) | Pub/Sub |
| ARCH-29 | `Tracer` | Traçage des appels aux modèles (sessions, traces, spans, générations) | `LangfuseTracer` si les clés sont configurées, sinon `NoopTracer` | `LangfuseTracer` |
| ARCH-33 | `PdfReader` | Lecture des PDF : pages et dimensions, couche texte, rendu des pages en image, signets, métadonnées Info et XMP, détection du chiffrement | pypdfium2 | pypdfium2 (image Docker) |
| ARCH-34 | `ImageProcessor` | Opérations d'image : dimensions, redimensionnement et encodage WebP, recadrage | Pillow | Pillow (image Docker) |
| ARCH-35 | `Extractor` | Extraction structurée du contenu (blocs typés, page, boîte englobante) avec OCR | Docling (Tesseract) | Docling (Tesseract, image Docker) |

| ID | Exigence |
|----|----------|
| ARCH-30 | Chaque port DOIT disposer d'une implémentation factice en mémoire pour les tests. |
| ARCH-31 | Les adaptateurs `LLMProvider` et `VisionProvider` DOIVENT déclarer le fournisseur, le modèle et les tokens consommés pour chaque appel, et les transmettre au `UsageLedger` et au `Tracer`. |
| ARCH-32 | Le choix des adaptateurs DOIT se faire par configuration, sans modification du noyau. |

### 4.3 Exécution cloud

| ID | Exigence |
|----|----------|
| ARCH-40 | L'API DOIT créer un job, publier `ingestion.requested` et répondre sans attendre l'exécution. |
| ARCH-41 | Le worker DOIT être exécuté sous forme de deux Cloud Run Jobs distincts : `worker-analysis` (séquence A) et `worker-generation` (séquence B). Ils PEUVENT partager la même image, avec des points d'entrée différents. |
| ARCH-42 | Un batch DEVRAIT être parallélisé à raison d'une tâche par document. |
| ARCH-43 | Un document de plus de 300 pages PEUT être découpé en tranches de pages pour l'étape P5. |
| ARCH-44 | Les étapes planifiées (T2) DOIVENT être reprises par un job déclenché par Cloud Scheduler. |

---

## 5. Contrat commun des étapes

| ID | Exigence |
|----|----------|
| STEP-01 | Chaque étape DOIT être implémentée comme une unité indépendante exposant : un identifiant (`P0` … `P13`), un nom court, ses dépendances, une fonction d'exécution prenant un contexte (document, version, configuration, ports) et retournant un résultat typé. |
| STEP-02 | Chaque étape DOIT lire ses entrées et écrire ses sorties exclusivement via `Storage`, sous `runs/{slug}/v{n}/{NN}_{dossier}/`, où `{NN}_{dossier}` est le dossier de l'étape dans l'arborescence de NAM-10 (par exemple `04_toc`, `06_toc`, `09_summaries`, `11_translations`, `12_chunks`), qui peut différer de son nom court (§5.2). |
| STEP-03 | Chaque étape DOIT être idempotente : même entrée et même configuration produisent le même résultat. Pour les étapes appelant un modèle, la température DOIT être fixée par configuration (0 par défaut) et la version du prompt enregistrée. |
| STEP-04 | Les prompts DOIVENT être versionnés dans le dépôt, dans `prompts/{étape}_{nom}.v{n}.md`. Le dépôt est la seule source de vérité des prompts (voir OBS-08). |
| STEP-05 | Chaque étape DOIT mettre à jour son statut dans `StateStore`. |
| STEP-06 | Une étape DOIT refuser de s'exécuter si l'une de ses dépendances n'est pas au statut `done` ou `skipped`. |
| STEP-07 | Toute erreur DOIT être enregistrée avec un code, un message et la trace, et passer l'étape au statut `failed` sans interrompre les autres documents d'un batch. |
| STEP-08 | Les appels réseau aux fournisseurs DOIVENT être réessayés avec attente exponentielle avant échec : 3 nouvelles tentatives par défaut après l'appel initial (`retries.max_attempts: 4` ; attentes 2 s, 8 s, 30 s). |
| STEP-09 | La relance d'une étape DOIT invalider (statut `pending`) les étapes qui en dépendent. |

### 5.1 Statuts

| Statut | Signification |
|--------|---------------|
| `pending` | En attente d'exécution |
| `scheduled` | En attente d'une fenêtre tarifaire creuse (T2) |
| `running` | En cours |
| `review` | Terminée, en attente de validation humaine |
| `done` | Terminée |
| `failed` | En échec |
| `skipped` | Désactivée par la configuration |

### 5.2 Ordre et dépendances

| Étape | Nom | Séquence | Dépend de | Appelle un modèle | Ignorée pour un article |
|-------|-----|:--------:|-----------|-------------------|:-----------------------:|
| P0 | `ingest` | A | — | Non | — |
| P1 | `preanalysis` | A | P0 | Oui (léger, vision si besoin) | — |
| P2 | `cover` | A | P1 | Non | — |
| P3 | `metadata` | A | P1 | Oui (léger) | — |
| P4 | `toc_draft` | A | P1, P3 | Oui (léger ou vision) | Oui |
| P5 | `extract` | A | P0 | Vision en repli (désactivé par défaut) | — |
| P6 | `toc_verify` | A | P4, P5 | Non | Oui |
| P7 | `structure` | A | P5, P6 | Non | Simplifiée (P7-08) |
| P8 | `summary_plan` | A | P7 | Oui (léger) | Simplifiée (P8-09) |
| — | *validation humaine* | A → B | P6, P8 | — | Plan uniquement |
| P9 | `summarize` | B | P8, validation | Oui (puissant) | Résumé unique (P9-08) |
| P10 | `thematic` | B | P6, P9 | Oui (puissant) | — |
| P11 | `translate` | B | P6, P9, P10 | Oui (puissant) | — |
| P12 | `chunk` | B | P7, P8, validation | Non | — |
| P13 | `export` | B | P2, P3, P7, P9, P10, P11, P12 | Non | — |

Pour un article, la dépendance de P7 envers P6 et celle de P10 et P11 envers P6 sont levées : P6 est au statut `skipped`.

### 5.3 Séquences et validation humaine

| ID | Exigence |
|----|----------|
| SEQ-01 | Le pipeline DOIT être exécuté en deux séquences : **A — Analyse** (P0 à P8) et **B — Génération** (P9 à P13). |
| SEQ-02 | À la fin de la séquence A, le document DOIT passer à l'état `awaiting_validation`. La séquence B NE DOIT PAS démarrer avant la validation humaine de la TDM vérifiée (P6) et du plan de résumés (P8). |
| SEQ-03 | Pour un article (P3-09), la validation DOIT porter uniquement sur le plan, réduit à une unité unique, et sur les métadonnées. |
| SEQ-04 | La validation DOIT être effectuée par le propriétaire du document ou par un `admin`, depuis l'interface (UI-22) ou la CLI (`delonghi validate`). |
| SEQ-05 | La validation DOIT enregistrer l'auteur, l'horodatage et la liste des éléments modifiés pendant la revue. |
| SEQ-06 | Une modification de la TDM pendant la revue DOIT relancer automatiquement P7 et P8, puis remettre le document à l'état `awaiting_validation`. |
| SEQ-07 | La validation DOIT déclencher la séquence B, en appliquant le mode de planification du job (T2). |
| SEQ-08 | Le contrôle de validation DOIT être configurable : `review_gate: required` (par défaut) ou `auto`. Avec `auto`, la séquence B démarre sans revue, sauf si une alerte de qualité est levée (SEQ-09). |
| SEQ-09 | Une alerte de qualité DOIT être levée et la revue rendue obligatoire, quelle que soit la valeur de `review_gate`, si : la proportion d'entrées `verified` ou `shifted` de P6 est inférieure à `min_verified_ratio` ; P4 a produit une TDM vide (`TOC_NOT_FOUND`) pour un document qui n'est pas un article ; P8 a dû corriger le plan pour violation d'invariant. |
| SEQ-10 | En mode Batch, la séquence A DOIT s'exécuter pour tous les documents, puis chaque document attend sa validation individuellement. L'interface DOIT permettre de valider plusieurs documents en une seule action (validation groupée), après consultation de leurs alertes. |
| SEQ-11 | Un document à l'état `awaiting_validation` depuis plus de 30 jours (valeur configurable) DEVRAIT être signalé dans le tableau de bord. |
| SEQ-13 | L'API DOIT permettre de lister les batchs d'un utilisateur et, pour un batch, les documents qu'il contient avec leur état (§5.3) et leurs alertes de qualité (SEQ-09). Un batch n'est pas une entité persistée : la liste DOIT être dérivée des jobs partageant le même `batch_id` (§14.2). L'accès DOIT respecter ROLE-13 (ses propres documents, sauf `admin`). |
| SEQ-14 | Le statut d'un `IngestionJob` (§14.2) DOIT refléter l'avancement de sa **séquence courante** (`sequence`), dérivé des statuts de ses étapes (§5.1) dans cet ordre : `failed` si une étape a échoué ; sinon `running` si une étape est en cours, ou si une étape est terminée alors qu'une autre reste à exécuter ; sinon `scheduled` si une étape attend une fenêtre creuse (SCH-03) ; sinon `done` si toutes les étapes de la séquence sont terminées. Une étape `skipped` (§5.2) ou `review` NE DOIT PAS retenir le job : la première n'est pas du travail en attente, la seconde est terminée au sens du §5.1. Un job dont la séquence A est terminée DOIT valoir `done` même si le document attend une validation humaine : c'est `Book.state` (SEQ-02, SEQ-12) qui dit qu'un humain doit agir. Un job qui n'a encore porté aucune étape de sa séquence courante DOIT valoir `pending`. |
| SEQ-15 | Le statut d'un job NE DOIT PAS être maintenu par des transitions propres : les étapes portent déjà l'avancement (STEP-05), et un second enregistrement du même avancement est un second endroit pour le contredire. La valeur enregistrée DOIT être rafraîchie à chaque écriture du job, pour que le filtre `list_jobs(status=…)` garde un sens, mais tout lecteur DOIT dériver le statut, de sorte qu'une valeur périmée ne puisse pas être servie. |
| SEQ-16 | L'API DOIT permettre de lister les jobs d'un document (§14.2), du plus récent au plus ancien. Un document a pu être ingéré plusieurs fois (NAM-12) et `Book` ne porte aucun identifiant de job : sans cette lecture, le `job_id` n'existe que dans la réponse du lancement, et l'écran de suivi d'UI-20 est inatteignable dès qu'elle est perdue. Le statut servi DOIT être dérivé (SEQ-14, SEQ-15). L'accès DOIT respecter ROLE-13 (ses propres documents, sauf `admin`). |

**États d'un document** :

| État | Signification |
|------|---------------|
| `analysis_pending` | Séquence A en attente |
| `analysis_running` | Séquence A en cours |
| `awaiting_validation` | Séquence A terminée, en attente de validation humaine |
| `generation_scheduled` | Validé, séquence B planifiée (heures creuses) |
| `generation_running` | Séquence B en cours |
| `completed` | Séquences A et B terminées |
| `failed` | Échec d'une étape bloquante |

| ID | Exigence |
|----|----------|
| SEQ-12 | Les changements d'état d'un document DOIVENT suivre le tableau des transitions ci-dessous. Toute autre transition DOIT être refusée (code `INVALID_STATE_TRANSITION`). |

**Transitions autorisées** :

| État de départ | États d'arrivée possibles | Motif |
|----------------|---------------------------|-------|
| `analysis_pending` | `analysis_running` | Démarrage de la séquence A |
| `analysis_running` | `awaiting_validation`, `generation_scheduled`, `generation_running`, `failed` | Fin de A ; passage direct à B avec `review_gate: auto` sans alerte (SEQ-08) ; échec |
| `awaiting_validation` | `analysis_running`, `generation_scheduled`, `generation_running` | Modification de la TDM en revue (SEQ-06) ; validation (SEQ-07) |
| `generation_scheduled` | `generation_running`, `failed` | Ouverture de la fenêtre creuse |
| `generation_running` | `completed`, `failed` | Fin de B |
| `completed` | `analysis_pending` | Nouvelle version (NAM-12) |
| `failed` | `analysis_pending`, `analysis_running`, `generation_running` | Relance (B seulement si elle avait déjà démarré, SEQ-02) |

---

## 6. Nommage et stockage des artefacts

### 6.1 Slug

| ID | Exigence |
|----|----------|
| NAM-01 | Chaque document DOIT recevoir à l'étape P0 un slug de la forme `{base}-{h8}`, où `h8` est constitué des 8 premiers caractères hexadécimaux du SHA-256 du fichier. |
| NAM-02 | `base` DOIT être dérivé du titre des métadonnées XMP s'il est exploitable, sinon du nom de fichier sans son extension `.pdf`. Un titre XMP est exploitable s'il n'est pas vide après la transformation de NAM-03, s'il n'est pas un titre générique (`Untitled`, `Sans titre`, `Document`, `Title`…) et s'il n'a pas la forme d'un nom de fichier (`Microsoft Word - …`, extension `.pdf`, `.docx`, `.odt`…). |
| NAM-03 | `base` DOIT être obtenu par : translittération ASCII (`anyascii`) ; passage en minuscules ; remplacement de toute suite de caractères hors `[a-z0-9]` par un tiret ; suppression des tirets en début et en fin ; troncature à 60 caractères sur une frontière de tiret. |
| NAM-04 | Si `base` est vide après transformation, il DOIT valoir `document`. |
| NAM-05 | Le slug NE DOIT PAS changer après sa création, même si le titre est corrigé. |
| NAM-06 | Le nom de fichier original DOIT être conservé dans les données du document. |
| NAM-07 | Un fichier dont le SHA-256 correspond à un document existant du même utilisateur DOIT être signalé comme doublon. L'utilisateur choisit alors de réutiliser le document existant ou de créer une nouvelle version. |

**Exemples normatifs** (repris dans les tests) :

| Nom de fichier | SHA-256 (début) | Slug |
|----------------|-----------------|------|
| `De la démocratie en Amérique (Tome 1).pdf` | `a71c0e94…` | `de-la-democratie-en-amerique-tome-1-a71c0e94` |
| `الحرية والدولة.pdf` | `3f9a2c1b…` | translittération `anyascii` + `-3f9a2c1b` |
| `???.pdf` | `00ff12ab…` | `document-00ff12ab` |

### 6.2 Arborescence

| ID | Exigence |
|----|----------|
| NAM-10 | Les artefacts DOIVENT suivre l'arborescence ci-dessous, identique en local (`./runs/`) et dans Cloud Storage (`gs://{bucket}/runs/`). |
| NAM-11 | Le préfixe numérique d'un dossier d'étape DOIT correspondre au numéro de l'étape. |
| NAM-12 | Une nouvelle version d'ingestion DOIT être créée dans un nouveau dossier `v{n+1}`. Les versions antérieures DOIVENT être conservées. |

```
runs/{slug}/
├── source.pdf
├── book.json
└── v{n}/
    ├── 00_ingest/diagnosis.json
    ├── 01_preanalysis/pages.json
    ├── 01_preanalysis/thumbs/p{NNNN}.webp
    ├── 02_cover/cover.webp
    ├── 02_cover/cover_thumb.webp
    ├── 03_metadata/explicit.json
    ├── 04_toc/draft.json
    ├── 04_toc/pages/p{NNNN}.png
    ├── 05_extract/docling.json
    ├── 05_extract/pages.jsonl
    ├── 05_extract/images/p{NNNN}_{k}.png
    ├── 05_extract/tables/p{NNNN}_{k}.json
    ├── 05_extract/tables/p{NNNN}_{k}.png
    ├── 06_toc/verified.json
    ├── 07_structure/tree.json
    ├── 08_summary_plan/plan.json
    ├── 09_summaries/summaries.json
    ├── 10_thematic/implicit.json
    ├── 11_translations/{lang}.json
    ├── 12_chunks/chunks.jsonl
    ├── 13_export/book.json
    ├── 13_export/chunks.jsonl
    ├── 13_export/book.md
    ├── 13_export/book.tei.xml
    ├── config.yaml
    └── usage.jsonl
```

`p{NNNN}` désigne l'index de page PDF, commençant à 1, sur 4 chiffres.

---

## 7. Étapes du pipeline

### P0 — `ingest`

**Entrée** : fichier PDF. **Sortie** : `00_ingest/diagnosis.json`.

| ID | Exigence |
|----|----------|
| P0-01 | L'étape DOIT calculer le SHA-256 du fichier et générer le slug (NAM-01 à NAM-04). |
| P0-02 | L'étape DOIT copier le fichier source vers `runs/{slug}/source.pdf`. |
| P0-03 | L'étape DOIT produire, pour chaque page : index, dimensions, présence d'une couche texte exploitable, nombre de caractères. Une couche texte est exploitable si elle compte au moins 20 caractères alphanumériques **et** si les caractères imprimables (hors caractères de contrôle) représentent au moins 80 % des caractères de la couche : une couche dominée par des caractères de contrôle, bien qu'au-dessus du seuil absolu, n'est pas exploitable. |
| P0-04 | L'étape DOIT extraire les signets (outline) avec leur niveau et leur page cible, et les métadonnées XMP et Info. |
| P0-05 | L'étape DOIT détecter la langue principale (`fra`, `eng`, `ara`, ou `und`) sur un échantillon de pages à couche texte. |
| P0-06 | L'étape DOIT refuser un PDF chiffré sans mot de passe, avec le code d'erreur `PDF_ENCRYPTED`. |
| P0-07 | L'étape DOIT qualifier le document de `native` (plus de 90 % des pages non blanches portent une couche texte exploitable et visible), `scanned` (moins de 10 %, ou dont la couche texte exploitable est intégralement rendue en mode invisible — une page océrisée) ou `mixed`. Une page est dite blanche si elle n'a ni couche texte exploitable ni image couvrant plus de 1 % de sa surface ; elle DOIT être exclue du calcul de la proportion. |

**Critères d'acceptation** : sur le corpus de référence, le type `native` / `scanned` / `mixed` et la langue principale sont corrects pour 100 % des documents.

---

### P1 — `preanalysis`

**Entrée** : `diagnosis.json`, PDF. **Sortie** : `01_preanalysis/pages.json`, vignettes.

| ID | Exigence |
|----|----------|
| P1-01 | L'étape DOIT analyser les `n` premières pages, avec `n = 15` si le document compte 300 pages ou moins, et `n = 23` au-delà. La valeur DOIT être surchargeable par configuration. |
| P1-02 | Si aucune page des `n` premières n'est classée `toc` et que le document n'a pas de signets exploitables (P4-02), l'étape DOIT analyser les `m` dernières pages, avec `m = 8` par défaut (configurable). Sinon, les dernières pages NE DOIVENT PAS être analysées. |
| P1-03 | L'étape DOIT attribuer à chaque page analysée une ou plusieurs classes parmi : `cover`, `blank`, `title`, `metadata`, `toc`, `front_matter`, `body`, `back_matter`. Chaque classe DOIT être accompagnée d'une confiance et d'une justification courte. |
| P1-04 | Pour chaque page, l'étape DOIT construire un descripteur textuel : texte tronqué (800 caractères), nombre de mots, présence d'image pleine page, proportion de lignes se terminant par un numéro, mots-clés détectés. |
| P1-05 | Pour une page sans couche texte, l'étape DOIT produire le descripteur à partir d'un OCR Tesseract en basse résolution (150 dpi). Si la confiance moyenne de cet OCR est inférieure au seuil configuré, la page DOIT être classée par le `VisionProvider` à partir de sa vignette. |
| P1-06 | La classification à partir des descripteurs DOIT être réalisée par le modèle `light`, en deux appels par document au plus (hors pages traitées par vision) : un pour les `n` premières pages, puis un pour les `m` dernières pages lorsque P1-02 l'exige. |
| P1-07 | L'étape DOIT produire une vignette WebP (largeur 300 px) de chaque page analysée. |
| P1-08 | Les mots-clés détectés DOIVENT inclure au minimum : `isbn`, `table des matières`, `sommaire`, `contents`, `table of contents`, `الفهرس`, `المحتويات`, `فهرس المحتويات`, `©`, `dépôt légal`. |

**Critères d'acceptation** : sur le corpus de référence, précision d'au moins 90 % sur les classes `cover`, `toc` et `metadata`.

---

### P2 — `cover`

**Entrée** : `pages.json`, PDF. **Sortie** : `02_cover/cover.webp`, `02_cover/cover_thumb.webp`.

| ID | Exigence |
|----|----------|
| P2-01 | L'étape DOIT sélectionner la première page classée `cover` par P1, ou à défaut la page 1. |
| P2-02 | L'étape DOIT produire deux rendus WebP : grand format (hauteur 1200 px) et vignette (hauteur 300 px). |
| P2-03 | L'étape NE DOIT PAS tenter de détecter automatiquement les pages doubles ou les couvertures décalées. |
| P2-04 | Le système DOIT permettre les rectifications suivantes : sélection d'une autre page, recadrage, téléversement d'une image, récupération via ISBN (OpenLibrary Covers). |
| P2-05 | Une rectification DOIT être enregistrée avec la provenance `manual` et l'opération appliquée. |
| P2-06 | *Supprimée en v1.1.0.* |
| P2-07 | Après un batch, l'utilisateur DOIT pouvoir ouvrir individuellement chaque document du batch et y appliquer les rectifications de P2-04, comme pour un document One Shot. |

---

### P3 — `metadata` (métadonnées explicites)

**Entrée** : `pages.json`, `diagnosis.json`. **Sortie** : `03_metadata/explicit.json`.

| ID | Exigence |
|----|----------|
| P3-01 | L'étape DOIT extraire les champs : `title`, `subtitle`, `authors[]`, `translators[]`, `editors[]`, `publisher`, `publication_place`, `publication_year`, `edition`, `isbn[]`, `series`, `language`, `page_count`, `original_title`, `original_language`, `original_publication_year` (année de première publication de l'œuvre, distincte de `publication_year`, année de l'édition traitée). |
| P3-02 | L'extraction DOIT exploiter les pages classées `title` et `metadata` par P1, via le modèle `light` avec une sortie conforme à un schéma JSON strict. |
| P3-03 | Les ISBN DOIVENT être détectés par expression régulière (ISBN-10 et ISBN-13) et validés par leur clé de contrôle. Un ISBN invalide NE DOIT PAS être retenu. |
| P3-04 | Les métadonnées XMP et Info DOIVENT être utilisées comme indices de faible confiance (au plus 0,4). |
| P3-05 | L'étape DOIT interroger OpenLibrary par ISBN, ou à défaut par titre et auteur. L'interrogation de Google Books PEUT être activée par configuration. |
| P3-06 | En cas de désaccord entre une valeur extraite des pages et une valeur externe, la valeur extraite des pages DOIT être retenue, et la valeur externe conservée dans `alternatives[]`. |
| P3-07 | Chaque champ DOIT être stocké avec `value`, `source` (`page:{n}`, `xmp`, `external:openlibrary`, `external:googlebooks`, `manual`), `confidence`, `confirmed_by[]` et `alternatives[]`. |
| P3-08 | À l'issue de l'extraction des métadonnées, l'étape DOIT déterminer le type de document `document_kind` : `book` ou `article`. |
| P3-09 | Un document DOIT être classé `article` s'il compte moins de `article_max_pages` pages (25 par défaut), ou s'il ne possède ni signets exploitables (P4-02) ni page classée `toc` par P1. Il DOIT être classé `book` dans les autres cas. Les chapitres isolés et documents courts sont traités comme des articles. |
| P3-10 | `document_kind` DOIT être modifiable par l'utilisateur pendant la revue (SEQ-02). Un changement de `article` vers `book` DOIT relancer P4 à P8. Un changement de `book` vers `article` DOIT passer P4 et P6 à `skipped` et relancer P7 et P8. |

**Critères d'acceptation** : sur le corpus de référence, `title`, `authors` et `isbn` (quand il figure dans le document) sont corrects pour 100 % des documents natifs et au moins 80 % des documents scannés.

---

### P4 — `toc_draft` (table des matières, tour 1)

**Entrée** : `diagnosis.json`, `pages.json`, PDF. **Sortie** : `04_toc/draft.json`, `04_toc/pages/`.

| ID | Exigence |
|----|----------|
| P4-01 | L'étape DOIT appliquer les stratégies dans l'ordre : (1) signets, (2) méthode visuelle, (3) méthode textuelle, selon les règles P4-02 à P4-05. |
| P4-02 | Si le document possède des signets couvrant au moins 3 entrées et dont les pages cibles sont croissantes, la stratégie `bookmarks` DOIT être utilisée. |
| P4-03 | Sinon, si la langue principale est `ara`, la stratégie `visual` DOIT être utilisée. |
| P4-04 | Sinon, la stratégie `textual` DOIT être utilisée. Si son score de qualité est inférieur au seuil `visual_fallback_min_score` (0,6 par défaut), la stratégie `visual` DOIT être appliquée, et le meilleur des deux résultats retenu. |
| P4-05 | La stratégie `visual` DOIT capturer en PNG (200 dpi) les pages classées `toc` et les soumettre au `VisionProvider` avec un prompt demandant la reproduction structurée de la TDM. |
| P4-06 | Chaque entrée DOIT comporter : `title`, `level` (1 = plus haut niveau), `declared_page_raw` (chaîne telle qu'imprimée), `declared_page_system` (`arabic`, `roman`, `arabic_indic`, `persian`, `none`), `declared_page_value` (entier ou `null`), `kind` suggéré, `source`. |
| P4-07 | Le score de qualité DOIT combiner : monotonie des `declared_page_value`, cohérence des niveaux (pas de saut de plus d'un niveau), nombre d'entrées, part du document couverte. Sa formule DOIT être documentée dans le code et testée. |
| P4-08 | Pour un document `book`, si la stratégie retenue ne produit aucune entrée, l'étape DOIT produire une TDM vide avec le statut `review` et le motif `TOC_NOT_FOUND`. |
| P4-09 | Pour un document `article` (P3-09), l'étape DOIT être au statut `skipped`. |

---

### P5 — `extract` (extraction du contenu)

**Entrée** : PDF, configuration OCR. **Sortie** : `05_extract/docling.json`, `05_extract/pages.jsonl`.

| ID | Exigence |
|----|----------|
| P5-01 | L'extraction DOIT être réalisée par Docling, avec Tesseract comme moteur OCR (langues `fra`, `eng`, `ara`). |
| P5-02 | Le mode OCR DOIT être configurable : `auto` (OCR des zones sans texte, par défaut), `force` (OCR de toutes les pages), `off`. |
| P5-03 | L'étape DOIT conserver pour chaque bloc : type (titre avec niveau, paragraphe, liste, tableau, figure, image, légende, note de bas de page), texte, page, boîte englobante. |
| P5-04 | L'étape DOIT retirer du flux de texte les en-têtes, pieds de page et numéros de page (blocs répétés en haut ou en bas des pages). |
| P5-05 | Les numéros de page imprimés détectés DOIVENT être conservés dans `pages.jsonl` (`printed_page_raw`, `printed_page_system`, `printed_page_value`). |
| P5-06 | L'étape DOIT recoller les mots coupés par un trait d'union en fin de ligne et normaliser le texte en Unicode NFC. |
| P5-07 | L'étape DOIT calculer un score de confiance OCR par page. |
| P5-08 | Le repli vision DOIT être **désactivé par défaut** (`fallback: none`). Lorsqu'il est activé (`fallback: vision`), toute page dont la confiance est inférieure à `min_confidence` (0,75 par défaut) DOIT être retraitée par le `VisionProvider` (DeepSeek-V4.1-Flash sur Vertex AI par défaut). Lorsqu'il est désactivé, ces pages DOIVENT être marquées `low_confidence: true` et signalées lors de la revue (SEQ-02). |
| P5-09 | La configuration DOIT permettre de forcer le `VisionProvider` sur une liste de pages ou sur l'ensemble du document. |
| P5-10 | `pages.jsonl` DOIT indiquer pour chaque page le moteur ayant produit le texte retenu (`text_layer`, `tesseract`, `vision:{model}`) et sa confiance. |
| P5-11 | Les pages retraitées par le `VisionProvider` DOIVENT être marquées `ocr_fallback: true`. |
| P5-12 | L'image Docker du worker DOIT embarquer les modèles Docling, afin qu'aucun téléchargement n'ait lieu à l'exécution. |
| P5-13 | Pour chaque page, l'étape DOIT conserver, en plus du texte : les **notes de bas de page**, les **images**, les **tableaux** et les **figures** qu'elle contient, listés dans `pages.jsonl` sous `elements[]`. |
| P5-14 | Chaque note de bas de page DOIT être conservée avec son appel (marque dans le texte), son texte, sa page et, quand il est détectable, l'identifiant du bloc qui contient son appel. |
| P5-15 | Chaque image et chaque figure DOIT être extraite dans un fichier PNG `05_extract/images/p{NNNN}_{k}.png` (`k` : rang sur la page, à partir de 1), avec sa légende si elle existe, sa boîte englobante et ses dimensions. |
| P5-16 | Chaque tableau DOIT être conservé sous forme structurée (lignes, colonnes, cellules fusionnées) dans `05_extract/tables/p{NNNN}_{k}.json`, ainsi qu'en Markdown et en HTML, avec sa légende si elle existe. Une capture PNG du tableau DOIT également être produite. |
| P5-17 | Les notes, images, tableaux et figures DOIVENT être référencés dans la structure (P7) et dans les exports (P13 : `note`, `figure` et `table` en TEI). |

---

### P6 — `toc_verify` (table des matières, tour 2)

**Entrée** : `draft.json`, `docling.json`, `pages.jsonl`. **Sortie** : `06_toc/verified.json`.

| ID | Exigence |
|----|----------|
| P6-01 | Pour chaque entrée du brouillon, l'étape DOIT rechercher le titre parmi les titres détectés par Docling, puis dans le texte des pages, par correspondance approximative (`rapidfuzz`, score `token_set_ratio`) sur texte normalisé (§13). |
| P6-02 | La recherche DOIT commencer dans une fenêtre de ±3 pages autour de la page attendue, puis s'étendre à l'ensemble du document si aucun résultat n'atteint `fuzzy_threshold` (85 par défaut). |
| P6-03 | L'étape DOIT convertir les numéros déclarés et imprimés en entiers pour les systèmes `arabic`, `roman` (majuscules et minuscules), `arabic_indic` (U+0660 à U+0669) et `persian` (U+06F0 à U+06F9). |
| P6-04 | L'étape DOIT calculer le décalage `pdf_page - declared_page_value` pour chaque entrée retrouvée et en déduire des segments de décalage constant. Un changement de décalage persistant sur au moins 2 entrées consécutives DOIT être interprété comme une rupture de segment. |
| P6-05 | Les numéros imprimés de `pages.jsonl` DOIVENT être utilisés pour valider ou corriger les segments de décalage. |
| P6-06 | Chaque entrée DOIT recevoir un statut parmi `verified`, `shifted`, `fuzzy`, `missing`, ainsi que `pdf_page`, `match_score` et `matched_text`. |
| P6-07 | Les entrées des systèmes `roman` et `arabic_indic` DOIVENT être traitées dans des segments de décalage distincts de ceux du système `arabic` lorsque les deux coexistent. |
| P6-08 | Si la proportion d'entrées `verified` ou `shifted` est inférieure à `min_verified_ratio` (0,8 par défaut), l'étape DOIT lever une alerte de qualité (SEQ-09). |
| P6-09 | Les corrections apportées pendant la revue DOIVENT être enregistrées avec la provenance `manual` et déclencher SEQ-06. |
| P6-10 | Pour un document `article`, l'étape DOIT être au statut `skipped`. |

**Critères d'acceptation** : sur le corpus de référence, au moins 95 % des entrées de TDM ont une `pdf_page` correcte après P6, sans intervention humaine, pour les documents natifs.

---

### P7 — `structure`

**Entrée** : `verified.json`, `docling.json`. **Sortie** : `07_structure/tree.json`.

| ID | Exigence |
|----|----------|
| P7-01 | L'étape DOIT construire un arbre de nœuds de profondeur variable à partir de la TDM vérifiée. |
| P7-02 | Le contenu d'un nœud DOIT s'étendre de la position de son titre jusqu'à la position du titre suivant de niveau inférieur ou égal. |
| P7-03 | Chaque nœud DOIT être typé parmi : `front_matter`, `preface`, `introduction`, `part`, `chapter`, `section`, `subsection`, `conclusion`, `appendix`, `notes`, `bibliography`, `index`, `other`. |
| P7-04 | Chaque nœud DOIT porter un identifiant stable formé du slug et du chemin positionnel (`{slug}/n01/n03/n02`). |
| P7-05 | Chaque nœud DOIT porter `tokens_own` (contenu propre, hors enfants) et `tokens_total` (avec ses enfants), calculés avec le tokenizer du modèle `strong`. |
| P7-06 | Le contenu situé avant la première entrée de la TDM DOIT être rattaché à un nœud `front_matter`. |
| P7-07 | Les nœuds `bibliography` et `index` DOIVENT être marqués `summarizable: false`. |
| P7-08 | Pour un document `article`, l'arbre DOIT se réduire à un nœud racine unique de type `other` couvrant tout le contenu. Les titres détectés par Docling PEUVENT être conservés comme nœuds enfants non résumables, pour le chunking (P12). |

---

### P8 — `summary_plan`

**Entrée** : `tree.json`, `docling.json` (P8-01 a besoin du texte propre de chaque nœud, que `tree.json` ne porte pas, seulement ses bornes de caractères). **Sortie** : `08_summary_plan/plan.json`.

| ID | Exigence |
|----|----------|
| P8-01 | L'étape DOIT transmettre au modèle `light` : l'arbre (titres, types, niveaux, `tokens_total`), les 100 premiers mots de chaque nœud résumable, et les seuils `min_tokens` (1 500) et `max_tokens` (12 000). |
| P8-02 | Le modèle DOIT retourner une stratégie parmi `chapters`, `aggregate_small_chapters`, `aggregate_sections`, `split_large_chapters`, `mixed`, une justification globale et une liste d'unités. |
| P8-03 | Chaque unité DOIT comporter : `id`, `kind` (`node`, `aggregate`, `synthetic_part`, `split`), `title`, `nodes[]`, `tokens`, `rationale`, et `parent_unit` le cas échéant. |
| P8-04 | Le regroupement de nœuds DOIT être décidé par le modèle à partir des titres et des extraits. Le système NE DOIT PAS utiliser d'embeddings. |
| P8-05 | Le code DOIT vérifier les invariants suivants après la réponse du modèle et corriger ou rejeter le plan en cas de violation : (a) une unité ne regroupe que des nœuds consécutifs ; (b) une unité ne traverse pas une frontière de nœud `part` ; (c) chaque nœud résumable est couvert exactement une fois ; (d) `min_tokens ≤ tokens ≤ max_tokens`, sauf pour un nœud isolé plus court que `min_tokens` sans voisin regroupable. |
| P8-06 | Une unité de type `split` DOIT découper un nœud aux frontières de ses enfants, ou à défaut aux frontières de paragraphes. |
| P8-07 | Le plan DOIT définir les niveaux de réduction (`unit`, `part`, `book`) utilisés par P9. |
| P8-08 | Le plan DOIT être modifiable dans l'interface (fusion, scission, renommage). Toute modification DOIT être revalidée par P8-05 et enregistrée avec la provenance `manual`. |
| P8-09 | Pour un document `article`, l'étape NE DOIT PAS appeler de modèle. Elle DOIT produire un plan à une seule unité couvrant le nœud racine, avec la stratégie `single` et le seul niveau `book`. |

---

### P9 — `summarize`

**Entrée** : `plan.json`, `docling.json`, `tree.json`, `explicit.json`. **Sortie** : `09_summaries/summaries.json`.

| ID | Exigence |
|----|----------|
| P9-01 | L'étape DOIT appliquer une stratégie map-reduce : résumé de chaque unité (map), puis combinaison selon les niveaux du plan, jusqu'au résumé général (`book`). |
| P9-02 | Les appels map DOIVENT pouvoir être exécutés en parallèle (concurrence configurable, 4 par défaut). |
| P9-03 | Les résumés DOIVENT être rédigés dans la langue principale du document (GEN-18). |
| P9-04 | Les prompts DOIVENT placer en tête un préfixe commun à toutes les unités du document (consignes, métadonnées, TDM), afin de bénéficier du cache de contexte du fournisseur. |
| P9-05 | Chaque résumé DOIT comporter : `id`, `target_id` (unité ou niveau), `level`, `language`, `text`, `generated_by`. |
| P9-06 | Les longueurs cibles DOIVENT être exprimées en tokens et configurables par niveau. Valeurs par défaut : **environ 1 500 tokens** pour une unité (chapitre ou regroupement), **environ 2 000 tokens** pour une partie (voir OPEN-07), **environ 2 500 tokens** pour le résumé général. Une tolérance de ±20 % DOIT être admise. |
| P9-07 | Le texte source transmis au modèle DOIT exclure les nœuds `summarizable: false`. |
| P9-08 | Pour un document `article`, l'étape DOIT produire un **seul résumé**, de niveau `book`. Si le texte dépasse la fenêtre de contexte du modèle, il PEUT être traité en plusieurs passes internes, mais seul le résumé final DOIT être conservé. |
| P9-09 | La longueur d'un résumé NE DOIT PAS dépasser `max_summary_ratio` (30 % par défaut) du nombre de tokens du texte résumé. Cette règle prévaut sur P9-06 pour les textes courts (voir OPEN-08). |

---

### P10 — `thematic` (métadonnées implicites)

**Entrée** : `verified.json`, `summaries.json` (résumé général), `explicit.json`. **Sortie** : `10_thematic/implicit.json`.

| ID | Exigence |
|----|----------|
| P10-01 | L'étape DOIT produire : `themes[]`, `subjects[]`, `disciplines[]`, `keywords[]` (5 à 10), `periods[]`, `places[]`, `persons[]`, `organizations[]`, `works[]`. |
| P10-02 | Les sources DOIVENT être la TDM vérifiée et le résumé général. Les entités nommées DOIVENT être extraites du résumé général. |
| P10-03 | Chaque entité nommée DOIT comporter `name` (forme du document), `original_form` (forme dans sa langue d'origine, si connue), `original_language` et `type`. |
| P10-04 | Toutes les valeurs DOIVENT porter la provenance `generated` et `generated_by`. |
| P10-05 | Les métadonnées implicites DOIVENT être éditables (création, modification, suppression), avec la provenance `manual`. |

---

### P11 — `translate`

**Entrée** : `verified.json`, `summaries.json`, `implicit.json`, profil de traduction. **Sortie** : `11_translations/{lang}.json`.

| ID | Exigence |
|----|----------|
| P11-01 | L'étape DOIT traduire : le titre, les titres de la TDM, tous les résumés, ainsi que `themes` et `subjects`. |
| P11-02 | L'étape NE DOIT PAS traduire le texte intégral du document (GEN-02). |
| P11-03 | Les langues cibles par défaut DOIVENT être les langues de l'ensemble {`fra`, `eng`, `ara`} différentes de la langue principale. Elles DOIVENT être configurables (voir OPEN-01). Si la langue principale est indéterminée (`und`) et que les cibles valent `auto`, l'étape NE DOIT PAS traduire : elle DOIT signaler le document (code `UNDETERMINED_LANGUAGE`). Des cibles explicites restent appliquées. |
| P11-04 | Un profil de traduction DOIT comporter : `id`, `name`, `owner`, `shared`, `instructions` (texte libre), `glossary[]` (entrées `{source_term, source_lang, target_term, target_lang, note}`), `model`. |
| P11-05 | Dans chaque texte traduit, la première occurrence d'une entité nommée de P10 DOIT être suivie de sa `original_form` entre parenthèses, si celle-ci diffère de la forme traduite. Les occurrences suivantes NE DOIVENT PAS la répéter. |
| P11-06 | Après traduction, le code DOIT vérifier le respect du glossaire et de P11-05, et consigner les écarts dans `issues[]`, sans bloquer l'étape. |
| P11-07 | Le système DOIT permettre de lancer la traduction des résumés d'un nœud donné, vers une langue et avec un profil choisis, depuis la CLI et depuis l'interface. |
| P11-08 | Les traductions sont destinées à l'indexation. Chaque traduction DOIT référencer son élément source (`target_id`, `source_lang`, `target_lang`, `profile_id`, `generated_by`). |

---

### P12 — `chunk`

**Entrée** : `tree.json`, `docling.json`, `plan.json`. **Sortie** : `12_chunks/chunks.jsonl`.

| ID | Exigence |
|----|----------|
| P12-01 | Le chunking DOIT être réalisé à l'intérieur des nœuds feuilles de la structure. Un chunk NE DOIT PAS traverser une frontière de nœud. |
| P12-02 | La taille maximale d'un chunk DOIT être de 512 tokens, avec un recouvrement de 64 tokens entre chunks consécutifs d'un même nœud (valeurs configurables). |
| P12-03 | Les coupures DOIVENT se faire en priorité aux frontières de paragraphes, puis de phrases. Un tableau NE DOIT PAS être coupé ; un tableau plus long que la taille maximale forme un chunk à part, marqué `oversized: true`. |
| P12-04 | Chaque chunk DOIT comporter `text` (texte brut) et `text_with_titles` (texte précédé du chemin de titres du nœud, séparés par ` > `). |
| P12-05 | Chaque chunk DOIT comporter : `id`, `slug`, `version`, `node_id`, `node_path` (titres), `unit_id`, `page_start`, `page_end`, `char_start`, `char_end`, `tokens`, `language`, `text_hash` (SHA-256 du texte brut normalisé), `rights_level`. |
| P12-06 | L'identifiant d'un chunk DOIT être stable entre deux versions tant que `node_id`, sa position dans le nœud et `text_hash` sont inchangés. |
| P12-07 | L'implémentation DEVRAIT s'appuyer sur le `HybridChunker` de Docling. |
| P12-08 | Les chunks DOIVENT être stockés en JSONL dans `Storage`. `StateStore` NE DOIT conserver que leur nombre et le chemin du fichier. |

---

### P13 — `export`

**Entrée** : artefacts des étapes précédentes. **Sortie** : `13_export/`.

| ID | Exigence |
|----|----------|
| P13-01 | L'étape DOIT produire les formats activés parmi `json`, `jsonl`, `markdown`, `tei`. |
| P13-02 | L'export `json` DOIT contenir le document complet conforme au schéma `schemas/v1/book.schema.json`, hors chunks. |
| P13-03 | L'export `jsonl` DOIT contenir un chunk par ligne, conforme à `schemas/v1/chunk.schema.json`. |
| P13-04 | L'export `markdown` DOIT contenir les métadonnées, la TDM, puis le contenu structuré par titres, chaque nœud étant suivi de son résumé dans un bloc de citation étiqueté comme généré. |
| P13-05 | L'export `tei` DOIT être conforme à TEI P5 et valider contre le schéma `tei_all` (ou un sous-ensemble ODD documenté dans `schemas/tei/`). |
| P13-06 | L'export `tei` DOIT contenir : un `teiHeader` renseigné à partir des métadonnées explicites (`titleStmt`, `publicationStmt`, `sourceDesc/biblStruct`) et implicites (`profileDesc/textClass/keywords`, `langUsage`) ; une division `front`, `body`, `back` ; des `div` imbriqués reproduisant l'arbre avec `@type`, `@n` et `@xml:id` ; un `pb` par saut de page avec `@n` (numéro imprimé) et `@facs` (page PDF) ; les notes en `note` ; `@xml:lang` sur `TEI` et sur les éléments de langue différente. |
| P13-07 | Dans l'export `tei`, les résumés DOIVENT figurer dans des `div type="summary"` portant `@resp` (référence au modèle générateur). |
| P13-08 | L'étape DOIT publier l'événement `book.ingested` (première version) ou `book.updated` (versions suivantes). |

---

## 8. Registre de consommation (T1)

| ID | Exigence |
|----|----------|
| USE-01 | Chaque appel à un `LLMProvider` ou à un `VisionProvider` DOIT produire un enregistrement comportant : `slug`, `version`, `step`, `unit_id` (si applicable), `provider`, `model`, `input_tokens`, `cached_input_tokens`, `output_tokens`, `pages` (si facturation à la page), `pricing_window` (`peak`, `off_peak`, `flat`), `unit_prices`, `cost_usd`, `latency_ms`, `prompt_version`, `status` (`ok`, `error`), `timestamp`. |
| USE-02 | Le coût DOIT être calculé au moment de l'appel à partir de `config/pricing.yaml`, versionné et daté. |
| USE-03 | `pricing.yaml` DOIT définir, pour chaque couple fournisseur-modèle : prix d'entrée, d'entrée en cache, de sortie, à la page le cas échéant, et les fenêtres tarifaires. |
| USE-04 | Les enregistrements DOIVENT être écrits dans `UsageLedger` et dans `runs/{slug}/v{n}/usage.jsonl`. |
| USE-05 | Le système DOIT fournir des agrégations par document, version, étape, modèle, utilisateur et mois. |
| USE-06 | Les quotas de coût (ROLE-14) DOIVENT être appliqués à partir du registre. Une étape qui ferait dépasser le quota DOIT passer au statut `failed` avec le code `QUOTA_EXCEEDED`. |
| USE-07 | Les appels en erreur DOIVENT être enregistrés, avec les tokens éventuellement facturés. |

---

## 9. Planification aux heures creuses (T2)

| ID | Exigence |
|----|----------|
| SCH-01 | Les fenêtres tarifaires de chaque fournisseur DOIVENT être définies dans `config/pricing.yaml`, en UTC, par jour de la semaine. |
| SCH-02 | Valeur initiale pour DeepSeek : heures pleines du lundi au vendredi de 01:00 à 04:00 et de 06:00 à 10:00 UTC ; heures creuses le reste du temps et toute la journée le samedi et le dimanche. Ces valeurs DOIVENT être vérifiées et mises à jour en cas de changement de tarification. |
| SCH-03 | Pour un job en mode `llm_schedule: off_peak`, toute étape appelant un modèle DeepSeek DOIT passer au statut `scheduled` si l'heure courante est en heures pleines, avec `scheduled_for` égal au début de la prochaine fenêtre creuse. |
| SCH-04 | Les étapes n'appelant pas de modèle facturé selon des fenêtres (P0, P2, P5 hors repli, P7, P12, P13) NE DOIVENT PAS être retardées. |
| SCH-05 | Une tâche Cloud Scheduler DOIT déclencher, au début de chaque fenêtre creuse, la reprise des étapes `scheduled`. |
| SCH-06 | Lorsqu'une fenêtre creuse se termine pendant l'exécution d'une étape, le comportement DOIT être configurable : `finish_step` (terminer l'étape en cours, défaut) ou `suspend` (suspendre entre deux appels). Voir OPEN-05. |
| SCH-07 | Le mode par défaut DOIT être `off_peak` pour les jobs Batch et `now` pour les jobs One Shot. |
| SCH-08 | Un utilisateur `batch` DOIT pouvoir forcer l'exécution immédiate d'un job planifié (« urgent »). |
| SCH-09 | En mode local, la CLI DOIT accepter `--llm-schedule off-peak` : elle DOIT alors afficher l'heure de reprise et PEUT attendre la fenêtre (option `--wait`) ou s'arrêter en laissant les étapes `scheduled`. |
| SCH-10 | Une étape différée DOIT être reprise avec les paramètres de la demande qui l'a créée. |

---

## 10. Configuration

| ID | Exigence |
|----|----------|
| CFG-01 | La configuration du pipeline DOIT être définie par un modèle Pydantic unique (`delonghi.core.config.PipelineConfig`). |
| CFG-02 | Le même modèle DOIT valider le fichier YAML de la CLI et les requêtes de l'API. |
| CFG-03 | Le JSON Schema de la configuration DOIT être généré à partir du modèle et publié dans `schemas/v1/config.schema.json`. Le front DOIT construire le panel de configuration à partir de ce schéma. |
| CFG-04 | La configuration effective d'un job DOIT être enregistrée dans `runs/{slug}/v{n}/config.yaml`. |
| CFG-05 | Le système DOIT fournir les presets `fast`, `quality` et `arabic_scanned`, définis dans `config/presets/`. |
| CFG-06 | Les secrets (clés d'API) NE DOIVENT PAS figurer dans la configuration du pipeline. Ils DOIVENT être lus depuis les variables d'environnement en local et depuis Secret Manager dans le cloud. |

**Configuration de référence** (valeurs par défaut) :

```yaml
version: 1
languages: [fra, eng, ara]

models:
  light:  { provider: deepseek, model: deepseek-v4-flash, temperature: 0 }
  strong: { provider: deepseek, model: deepseek-v4-pro,   temperature: 0 }
  vision: { provider: vertex,   model: deepseek-v4.1-flash-maas, region: global }

steps:
  preanalysis:
    head_pages: auto          # 15 si ≤ 300 pages, 23 au-delà
    tail_pages: 8             # analysées seulement si aucune TDM trouvée (P1-02)
    lowres_ocr_min_confidence: 0.6
  cover:
    page: auto
  metadata:
    enrich: [openlibrary]     # googlebooks en option
    article_max_pages: 25     # en dessous : document de type article (P3-09)
  toc:
    draft:
      visual_for_languages: [ara]
      visual_fallback_min_score: 0.6
    verify:
      fuzzy_threshold: 85
      search_window_pages: 3
      min_verified_ratio: 0.8
  extract:
    ocr:
      mode: auto              # auto | force | off
      engine: tesseract
      fallback: none          # none (défaut) | vision
      min_confidence: 0.75
      force_vision_pages: []
      force_vision_all: false
    remove_headers_footers: true
    keep: [footnotes, images, tables, figures]
  summary_plan:
    min_tokens: 1500
    max_tokens: 12000
  summarize:
    model: strong
    language: source
    concurrency: 4
    lengths_tokens:
      unit: 1500
      part: 2000
      book: 2500
    length_tolerance: 0.2
    max_summary_ratio: 0.3
  thematic:
    model: strong
  translate:
    model: strong
    targets: auto             # langues de {fra, eng, ara} ≠ langue principale
    profile: default
  chunk:
    max_tokens: 512
    overlap_tokens: 64
    inject_titles: true
  export:
    formats: [json, jsonl, markdown, tei]

scheduling:
  llm_schedule: auto          # auto = off_peak (batch), now (oneshot)
  on_window_end: finish_step

review:
  review_gate: required       # required | auto (SEQ-08)
  stale_after_days: 30

observability:
  tracer: langfuse            # langfuse | noop
  langfuse_host: https://cloud.langfuse.com   # région Europe
  capture_io: full            # full | metadata_only
  sample_rate: 1.0
  environment: auto           # local | test | prod (déduit du contexte si auto)

retries:
  max_attempts: 4
  backoff_seconds: [2, 8, 30]

limits:
  max_upload_mb: 200          # NFR-22
```

---

## 11. Interface en ligne de commande

| ID | Exigence |
|----|----------|
| CLI-01 | La CLI DOIT être exposée sous la commande `delonghi` et implémentée avec Typer. |
| CLI-02 | Toutes les commandes DOIVENT accepter `--config PATH` et `--runs-dir PATH` (défaut `./runs`). |
| CLI-03 | Les commandes acceptant un document DOIVENT accepter indifféremment un chemin de PDF ou un slug. |
| CLI-04 | Les commandes DOIVENT retourner le code `0` en cas de succès, `1` en cas d'erreur d'exécution, `2` en cas d'erreur d'usage, `3` si des étapes restent au statut `review` ou `scheduled`. |
| CLI-05 | Les commandes de consultation DOIVENT accepter `--json` pour une sortie structurée. |

| Commande | Description |
|----------|-------------|
| `delonghi analyze PDF` | Exécute la séquence A (P0 à P8) et s'arrête à l'état `awaiting_validation` |
| `delonghi generate DOC [--llm-schedule now\|off-peak] [--wait]` | Exécute la séquence B (P9 à P13) sur un document validé |
| `delonghi run PDF [--from STEP] [--to STEP] [--llm-schedule …] [--wait]` | Exécute la séquence A, puis la séquence B si `review_gate: auto` et sans alerte de qualité. Sinon, s'arrête à la validation (code de sortie 3) |
| `delonghi batch DIR [--llm-schedule …] [--wait]` | Exécute la séquence A sur tous les PDF d'un dossier |
| `delonghi review DOC` | Affiche le résumé de revue : TDM vérifiée et écarts, plan de résumés, alertes de qualité, pages à faible confiance |
| `delonghi step STEP DOC` | Exécute une seule étape |
| `delonghi status DOC` | Affiche le statut de chaque étape |
| `delonghi artifacts DOC [--step STEP] [--open] [--version N]` | Liste les artefacts d'un document (étape, statut, fichier, taille, date) ou affiche le contenu d'un artefact |
| `delonghi usage DOC [--by step\|model]` | Affiche le registre de consommation agrégé |
| `delonghi translate DOC --node NODE_ID --to LANG [--profile ID]` | Traduit les résumés d'un nœud |
| `delonghi toc DOC --edit` | Ouvre la TDM vérifiée dans l'éditeur (`$EDITOR`) et la revalide |
| `delonghi validate DOC… [--generate]` | Valide un ou plusieurs documents à l'état `awaiting_validation` (SEQ-04) et, avec `--generate`, lance la séquence B |
| `delonghi export DOC [--format FMT…]` | Relance l'export |
| `delonghi schema [--out DIR]` | Génère les JSON Schema (`config`, `book`, `chunk`) |

---

## 12. API REST

| ID | Exigence |
|----|----------|
| API-01 | L'API DOIT être implémentée avec FastAPI et exposer sa spécification OpenAPI à `/openapi.json`. |
| API-02 | Toutes les routes, sauf les routes publiques et la route de déclenchement interne (API-06), DOIVENT exiger un jeton Firebase Authentication valide. |
| API-03 | Les permissions DOIVENT être vérifiées selon la matrice du §3.2. |
| API-04 | Le client TypeScript du front DOIT être généré à partir de la spécification OpenAPI. |
| API-05 | Les erreurs DOIVENT suivre le format `{ "error": { "code": str, "message": str, "details": object } }`. |
| API-06 | La route de déclenchement interne NE DOIT PAS être accessible publiquement : elle DOIT exiger un jeton OIDC Google émis pour le compte de service de la souscription Pub/Sub, et NE DOIT PAS accepter de jeton Firebase Authentication. Elle NE DOIT PAS exécuter d'étape du pipeline (ARCH-06) : elle DOIT se limiter à démarrer le Cloud Run Job correspondant. Son traitement DOIT être idempotent, Pub/Sub pouvant livrer un même message plusieurs fois. |

| Méthode | Route | Rôle minimal | Description |
|---------|-------|--------------|-------------|
| GET | `/public/books` | viewer | Liste des documents de démonstration |
| GET | `/public/books/{slug}` | viewer | Détail d'un document de démonstration |
| GET | `/me` | tester | Profil, rôle, quotas et consommation |
| POST | `/uploads` | tester | URL signée de téléversement |
| POST | `/requests` | tester | Demande d'ingestion (tester) |
| GET | `/requests` | tester | Demandes de l'utilisateur (toutes pour admin) |
| POST | `/requests/{id}/approve` | admin | Validation, avec configuration éventuellement modifiée |
| POST | `/requests/{id}/reject` | admin | Refus avec motif |
| POST | `/jobs` | oneshot | Lancement One Shot |
| POST | `/batches` | batch | Lancement Batch |
| GET | `/batches` | batch | Batchs de l'utilisateur (tous pour admin) |
| GET | `/batches/{id}` | batch | Documents d'un batch, avec leur état et leurs alertes |
| GET | `/books/{slug}/jobs` | tester | Jobs d'un document, du plus récent au plus ancien (SEQ-16) |
| GET | `/jobs/{id}` | tester | Statut d'un job et de ses étapes (SEQ-14) |
| POST | `/jobs/{id}/run-now` | batch | Exécution immédiate d'un job planifié |
| POST | `/books/{slug}/steps/{step}/rerun` | oneshot | Relance d'une étape |
| GET | `/books/{slug}/review` | tester | Synthèse de revue (TDM, plan, alertes, pages à faible confiance) |
| POST | `/books/{slug}/validate` | tester | Validation de la séquence A et déclenchement de la séquence B |
| POST | `/batches/{id}/validate` | batch | Validation groupée de documents d'un batch (liste de slugs) |
| PATCH | `/books/{slug}/document-kind` | tester | Changement de type `book` / `article` (P3-10) |
| GET | `/books` | tester | Documents de l'utilisateur (filtres : langue, statut, auteur, thème) |
| GET | `/books/{slug}` | tester | Document complet (hors chunks) |
| PATCH | `/books/{slug}/metadata` | tester | Modification des métadonnées explicites et implicites |
| POST | `/books/{slug}/cover` | tester | Rectification de la couverture |
| GET | `/books/{slug}/toc` | tester | TDM vérifiée et URL des images des pages de TDM |
| PUT | `/books/{slug}/toc` | tester | Remplacement de la TDM (correction humaine) |
| GET / PUT | `/books/{slug}/summary-plan` | tester | Lecture et modification du plan de résumés |
| GET | `/books/{slug}/summaries` | tester | Résumés |
| GET | `/books/{slug}/translations?lang=` | tester | Traductions |
| POST | `/books/{slug}/translations` | oneshot | Traduction des résumés d'un nœud |
| GET | `/books/{slug}/chunks` | tester | Chunks (pagination par curseur) |
| GET | `/books/{slug}/artifacts` | tester | Liste des artefacts et URL signées |
| GET | `/books/{slug}/usage` | tester | Registre de consommation agrégé |
| GET | `/books/{slug}/exports/{format}` | tester | Téléchargement d'un export |
| CRUD | `/translation-profiles` | oneshot | Profils de traduction |
| GET / PATCH | `/admin/users` | admin | Gestion des utilisateurs, rôles et quotas |
| GET / PUT | `/admin/config` | admin | Configuration par défaut et presets |
| GET | `/admin/dashboard` | admin | Indicateurs agrégés |
| POST | `/admin/books/{slug}/demo` | admin | Marquage comme document de démonstration |
| POST | `/internal/pubsub/{event}` | — (OIDC Pub/Sub) | Déclenchement d'un Cloud Run Job depuis un événement (API-06, DEC-31) |

---

## 13. Multilinguisme

| ID | Exigence |
|----|----------|
| NFR-ML-01 | Les langues supportées DOIVENT être `fra`, `eng` et `ara` (codes ISO 639-3 ; codes ISO 639-1 dans les attributs `xml:lang`). |
| NFR-ML-02 | Une fonction de normalisation DOIT être appliquée aux comparaisons (P6, contrôles de P11, `text_hash`) : NFC, minuscules, réduction des espaces, retrait de la ponctuation ; pour l'arabe en plus : unification أ إ آ ٱ → ا, ى → ي, retrait des diacritiques (U+064B à U+065F, U+0670) et du tatwīl (U+0640). |
| NFR-ML-03 | Le texte original NE DOIT PAS être altéré par la normalisation. Les données, l'affichage et les exports DOIVENT utiliser le texte original. |
| NFR-ML-04 | Le front DOIT afficher le contenu arabe de droite à gauche (`dir="auto"`), y compris dans les contenus mêlant plusieurs écritures. |

---

## 14. Modèle de données

### 14.1 Schémas

| ID | Exigence |
|----|----------|
| DATA-01 | Les entités DOIVENT être définies en Pydantic dans `delonghi.core.models`. |
| DATA-02 | Les JSON Schema `book`, `chunk` et `config` DOIVENT être générés dans `schemas/v1/` et versionnés. Toute modification incompatible DOIT incrémenter la version majeure du schéma. |
| DATA-03 | Toute sortie persistée DOIT déclarer `schema_version`. |

### 14.2 Entités

**Book**

| Champ | Type | Description |
|-------|------|-------------|
| `slug` | str | Identifiant (NAM-01) |
| `sha256` | str | Empreinte du fichier |
| `original_filename` | str | Nom de fichier d'origine |
| `owner_id` | str | Propriétaire |
| `is_demo` | bool | Document de démonstration |
| `rights_level` | enum | `public_domain`, `licensed`, `copyrighted` (défaut) |
| `current_version` | int | Version courante |
| `main_language` | str | Langue principale |
| `languages` | list[str] | Langues détectées |
| `doc_type` | enum | `native`, `scanned`, `mixed` |
| `document_kind` | enum | `book`, `article` (P3-08) |
| `state` | enum | État du document (§5.3) |
| `validation` | Validation | `validated_by`, `validated_at`, `changed[]`, `alerts[]` |
| `page_count` | int | Nombre de pages |
| `cover` | Cover | URI, page source, rectification appliquée |
| `metadata_explicit` | dict[str, Field] | P3 |
| `metadata_implicit` | ImplicitMetadata | P10 |
| `toc` | list[TocEntry] | P6 |
| `page_offsets` | list[OffsetSegment] | P6 |
| `structure` | Node | Racine de l'arbre (P7) |
| `summary_plan` | SummaryPlan | P8 |
| `summaries` | list[Summary] | P9 |
| `translations` | list[Translation] | P11 |
| `chunks_uri` | str | Chemin du fichier JSONL (P12) |
| `chunk_count` | int | Nombre de chunks |
| `usage_summary` | UsageSummary | Totaux par étape et par modèle |
| `schema_version` | str | Version du schéma |

**Field** : `value`, `source`, `confidence`, `confirmed_by[]`, `alternatives[]`, `updated_at`.

**TocEntry** : `id`, `title`, `level`, `kind`, `declared_page_raw`, `declared_page_system`, `declared_page_value`, `pdf_page`, `status` (`verified`, `shifted`, `fuzzy`, `missing`), `match_score`, `matched_text`, `source`.

**OffsetSegment** : `system`, `from_pdf_page`, `to_pdf_page`, `offset`.

**Node** : `id`, `kind`, `title`, `level`, `toc_entry_id`, `page_start`, `page_end`, `char_start`, `char_end`, `tokens_own`, `tokens_total`, `summarizable`, `children[]`.

**SummaryPlan** : `strategy`, `rationale`, `units[]` (`id`, `kind`, `title`, `nodes[]`, `tokens`, `rationale`, `parent_unit`), `levels[]`, `source`.

**Summary** : `id`, `target_id`, `level`, `language`, `text`, `generated_by`.

**ImplicitMetadata** : `themes[]`, `subjects[]`, `disciplines[]`, `keywords[]`, `periods[]`, `places[]`, `persons[]`, `organizations[]`, `works[]`. Chaque entité : `name`, `original_form`, `original_language`, `type`, `source`.

**Translation** : `id`, `target_type` (`title`, `toc_entry`, `summary`, `theme`, `subject`), `target_id`, `source_lang`, `target_lang`, `text`, `profile_id`, `issues[]`, `generated_by`.

**Chunk** : voir P12-05.

**IngestionJob** : `id`, `slug`, `version`, `user_id`, `mode` (`oneshot`, `batch`), `batch_id`, `config`, `llm_schedule`, `review_gate`, `status`, `sequence` (`A`, `B`), `steps[]` (`step`, `status`, `scheduled_for`, `started_at`, `ended_at`, `artifact_uris[]`, `error`, `request`), `created_at`.

`request` porte les paramètres de la demande qui a créé l'étape, quand elle en a (par exemple le nœud, la langue et le profil d'une traduction ponctuelle, P11-07). Il est vide pour une étape exécutée dans le cours normal d'une séquence. C'est ce qui permet de reprendre une étape différée avec les paramètres demandés (SCH-10).

`status` est dérivé des statuts des étapes de la séquence courante (SEQ-14) : la valeur enregistrée n'est qu'un cache rafraîchi à chaque écriture du job, au service du filtre `list_jobs(status=…)`, jamais une seconde source d'avancement (SEQ-15, DEC-34).

**IngestionRequest** : `id`, `user_id`, `upload_uri`, `config`, `rights_declaration` (texte et horodatage), `status` (`pending`, `approved`, `rejected`), `admin_comment`, `job_id`.

**TranslationProfile** : voir P11-04.

**UsageRecord** : voir USE-01.

**User** : `id`, `email`, `display_name`, `role`, `quotas`, `created_at`, `disabled`.

**AdminDefaults** : `id` (toujours `default`), `config` (fragment de `PipelineConfig`), `updated_by`, `updated_at`. Voir DATA-13.

### 14.3 Répartition du stockage

| ID | Exigence |
|----|----------|
| DATA-10 | Les fichiers (PDF, images, artefacts, chunks, exports) DOIVENT être stockés dans `Storage`. |
| DATA-11 | Les entités `Book` (hors chunks et hors contenu extrait), `IngestionJob`, `IngestionRequest`, `TranslationProfile`, `UsageRecord`, `User` et `AdminDefaults` DOIVENT être stockées dans `StateStore`. |
| DATA-12 | Aucun document Firestore NE DOIT dépasser 900 Kio. Les données volumineuses DOIVENT être externalisées dans `Storage` et référencées par URI. |
| DATA-13 | La configuration par défaut modifiable par l'`admin` DOIT être persistée comme une entité `AdminDefaults` unique (document singleton) dans `StateStore`. Elle DOIT être un sur-ensemble partiel de `PipelineConfig` (CFG-01), fusionné au-dessus de la configuration de référence et sous le preset et la configuration de la requête. Les presets (CFG-05) restent définis par des fichiers et NE DOIVENT PAS être modifiables par l'API. |

---

## 15. Événements

| ID | Exigence |
|----|----------|
| EVT-01 | Les événements DOIVENT être publiés via `EventPublisher` au format JSON avec `event`, `schema_version`, `slug`, `version`, `timestamp` et `payload`. |

| Événement | Émis par | Payload |
|-----------|----------|---------|
| `ingestion.requested` | API | `job_id` |
| `step.completed` | Worker | `job_id`, `step`, `status` |
| `analysis.completed` | Worker (séquence A) | `job_id`, `alerts[]` |
| `analysis.validated` | API | `job_id`, `validated_by`, `changed[]` |
| `generation.requested` | API | `job_id`, `llm_schedule`, `scheduled_for` |
| `book.ingested` | P13 | `book_uri`, `chunks_uri`, `languages` |
| `book.updated` | P13 | `book_uri`, `chunks_uri`, `changed[]` (éléments modifiés) |

---

## 16. Front-end

### 16.1 Exigences techniques

| ID | Exigence |
|----|----------|
| UI-01 | Le front DOIT être une application monopage React + TypeScript construite avec Vite, utilisant shadcn/ui, TanStack Query, React Router et `pdf.js`. Chaque écran du §16.2 DOIT être atteignable par une URL propre. |
| UI-02 | Le front DOIT être hébergé sur Firebase Hosting. |
| UI-03 | Les données des documents de démonstration DOIVENT être pré-générées en fichiers JSON statiques servis par Firebase Hosting. Les écrans accessibles au `viewer` NE DOIVENT PAS appeler l'API. |
| UI-04 | L'interface DOIT être en français. L'internationalisation DOIT être prévue dans le code (fichiers de traduction). |
| UI-05 | Les contenus générés DOIVENT être visuellement identifiés comme tels. |

### 16.2 Écrans

| ID | Écran | Exigences |
|----|-------|-----------|
| UI-10 | Accueil public | Présentation du projet, schéma du pipeline, accès aux documents de démonstration, liens vers le dépôt GitHub et le CV. |
| UI-11 | Bibliothèque | Grille des couvertures, filtres par langue, statut, auteur, thème et niveau de droits. |
| UI-12 | Lecteur | PDF original et contenu extrait côte à côte, synchronisés par page. Panneau latéral : TDM, structure, plan de résumés, résumés, métadonnées, traductions, chunks. |
| UI-13 | Fiche du document | Métadonnées explicites et implicites éditables, avec provenance et confiance. Registre de consommation (tableau et graphique par étape et par modèle). |
| UI-14 | Correction de la TDM | Images des pages classées `toc` (avec zoom) affichées à côté de la TDM éditable (titre, niveau, numéro déclaré, page PDF). Entrées `shifted`, `fuzzy` et `missing` mises en évidence. Accès à la page PDF de chaque entrée. Action de validation qui relance les étapes en aval. |
| UI-15 | Couverture | Galerie des vignettes de P1, sélection d'une autre page, recadrage, téléversement, récupération par ISBN. Accessible pour chaque document, y compris issu d'un batch (P2-07). |
| UI-16 | Plan de résumés | Unités avec titre, nœuds, taille et justification. Fusion, scission, renommage, validation. |
| UI-17 | Traduction | Sélection d'un nœud, d'une langue cible et d'un profil, puis lancement. Affichage des traductions et des écarts (`issues`). |
| UI-18 | Profils de traduction | Création et modification : consignes, glossaire (import et export CSV), modèle, partage. |
| UI-19 | Nouvelle ingestion | Téléversement simple ou multiple, sélection d'un preset, panel de configuration généré à partir du JSON Schema, choix du mode de planification (batch), déclaration de droits (tester). |
| UI-20 | Suivi des jobs | État du document (§5.3), statut par séquence et par étape, heure prévue des étapes `scheduled`, journaux, relance, exécution immédiate. |
| UI-22 | Revue et validation | Pour un document à l'état `awaiting_validation` : alertes de qualité, type de document (`book` / `article`, modifiable), métadonnées, TDM (écran UI-14), plan de résumés (écran UI-16), pages à faible confiance avec leur image. Action « Valider et lancer la génération ». Pour un batch : liste des documents en attente avec leurs alertes, sélection multiple et validation groupée (SEQ-10). |
| UI-23 | Éléments de page | Dans le lecteur (UI-12), affichage par page des notes de bas de page, images, tableaux (rendu structuré) et figures, avec leurs légendes. |
| UI-21 | Administration | Demandes, utilisateurs, rôles et quotas, configuration par défaut et presets, profils partagés, tableau de bord. |

---

## 17. Fournisseurs de modèles et observabilité

### 17.1 Fournisseurs de modèles

| ID | Exigence |
|----|----------|
| AI-01 | Le fournisseur `deepseek` DOIT utiliser l'API directe de DeepSeek via un client compatible OpenAI. |
| AI-02 | Le fournisseur `vertex` DOIT utiliser les modèles gérés (MaaS) de Vertex AI par leur point d'accès compatible OpenAI (`…/endpoints/openapi/chat/completions`), authentifié par les identifiants Google (ADC). Le rôle `vision` utilise par défaut DeepSeek-V4.1-Flash (`deepseek-v4.1-flash-maas`, région `global`) ; Gemini et Claude restent optionnels. Le modèle et la région DOIVENT rester configurables (AI-03), la disponibilité des modèles gérés n'étant pas garantie dans la durée. |
| AI-03 | Les rôles de modèle `light`, `strong` et `vision` DOIVENT être attribuables par configuration à tout couple fournisseur-modèle supporté. |
| AI-04 | Tout appel produisant une sortie structurée DOIT valider la réponse contre un schéma Pydantic et, en cas d'échec, réessayer une fois avec le message d'erreur de validation avant de passer l'étape en `failed` (code `INVALID_MODEL_OUTPUT`). |
| AI-05 | Les adaptateurs DOIVENT relever les tokens d'entrée, d'entrée en cache et de sortie retournés par le fournisseur. À défaut, ils DOIVENT les estimer (approximation par le nombre de caractères, ou tokenizer du modèle s'il est disponible) et marquer l'enregistrement `estimated: true`. |
| AI-06 | Les appels aux modèles DOIVENT être tracés via le port `Tracer`, selon les exigences du §17.2. |

### 17.2 Observabilité des appels aux modèles (Langfuse)

**Service retenu** : Langfuse Cloud, offre gratuite « Hobby », région Europe.

| ID | Exigence |
|----|----------|
| OBS-01 | Le traçage DOIT passer exclusivement par le port `Tracer` (ARCH-29). Le noyau (`delonghi.core`) NE DOIT PAS importer le SDK Langfuse. |
| OBS-02 | L'adaptateur `LangfuseTracer` DOIT utiliser le SDK Python officiel de Langfuse, dans une version majeure figée dans `pyproject.toml`. |
| OBS-03 | L'adaptateur `NoopTracer` DOIT être utilisé lorsque les variables `LANGFUSE_PUBLIC_KEY` et `LANGFUSE_SECRET_KEY` sont absentes, lorsque `observability.tracer` vaut `noop`, et dans tous les tests (QA-06). L'absence de Langfuse NE DOIT PAS empêcher l'exécution du pipeline. |
| OBS-04 | Le traçage DOIT suivre la hiérarchie suivante : **session** = version d'un document (`{slug}/v{n}`) ; **trace** = une exécution d'étape (nom : `{étape}_{nom}`) ; **span** = sous-opération d'une étape (unité map, niveau reduce, langue cible, page repassée en vision) ; **generation** = un appel à un modèle. |
| OBS-05 | Chaque trace DOIT porter : `session_id`, `user_id` (identifiant interne), les tags `step:{étape}`, `mode:{oneshot\|batch\|local}`, `env:{local\|test\|prod}`, et en métadonnées `slug`, `version`, `job_id`, `batch_id`. |
| OBS-06 | Chaque génération DOIT porter : `model`, `provider`, paramètres du modèle (température, longueur maximale), entrée, sortie, tokens (`input`, `cached_input`, `output`), `pages` le cas échéant, latence, statut, et en métadonnées `prompt_name`, `prompt_version`, `pricing_window`, `usage_record_id`. |
| OBS-07 | Le coût transmis à Langfuse pour chaque génération DOIT être celui calculé par le `UsageLedger` (USE-02). Le calcul de coût propre à Langfuse NE DOIT PAS être utilisé comme référence. Le `UsageLedger` reste la seule source de vérité des coûts et des quotas. |
| OBS-08 | La fonctionnalité de gestion de prompts de Langfuse NE DOIT PAS être utilisée. Les prompts sont gérés dans le dépôt (STEP-04). Langfuse reçoit uniquement leur nom et leur version en métadonnées (OBS-06). |
| OBS-09 | Pour les appels DeepSeek, l'adaptateur DOIT utiliser le client OpenAI standard (`base_url` de l'API DeepSeek) et créer la génération explicitement via le port `Tracer`, avec les informations d'OBS-06 (comme OBS-10). L'intégration Langfuse du client OpenAI NE DOIT PAS être utilisée, pour éviter une génération en double. |
| OBS-10 | Pour les appels Vertex AI (DeepSeek-V4.1-Flash, Gemini, Claude), l'adaptateur DOIT créer la génération explicitement, avec les mêmes informations que pour OBS-06. |
| OBS-11 | Avec `capture_io: full` (valeur par défaut), l'entrée et la sortie complètes de chaque génération DOIVENT être transmises. Pour un appel de vision, l'entrée DOIT être représentée par le prompt et la référence de la page (`slug`, `version`, index de page), et NE DOIT PAS contenir l'image. Avec `capture_io: metadata_only`, seules les métadonnées, les tokens, le coût et la latence DOIVENT être transmis. |
| OBS-12 | Le worker et la CLI DOIVENT vider le tampon d'envoi du `Tracer` (`flush`) avant la fin du processus, y compris en cas d'erreur. Un test DOIT vérifier cet appel. |
| OBS-13 | Une erreur de communication avec Langfuse NE DOIT PAS faire échouer une étape. Elle DOIT être journalisée au niveau `warning`. |
| OBS-14 | Les erreurs de modèle (exception, sortie invalide selon AI-04, nouvelle tentative selon STEP-08) DOIVENT être tracées comme des générations au statut d'erreur, avec le message d'erreur. |
| OBS-15 | Les résultats de l'évaluation des résumés (QA-09) DOIVENT être enregistrés comme scores Langfuse rattachés aux générations ou aux traces concernées. |
| OBS-16 | Les jeux de données de référence pour la non-régression des prompts et des modèles DEVRAIENT être gérés comme jeux de données Langfuse, alimentés depuis `benchmarks/`. |
| OBS-17 | Le taux d'échantillonnage (`sample_rate`) DOIT être configurable. Il vaut 1,0 par défaut. |
| OBS-18 | Le volume mensuel d'unités Langfuse DEVRAIT être suivi. Si la consommation prévisible dépasse le quota de l'offre gratuite, `sample_rate` DEVRAIT être abaissé pour les étapes P11 et P5 (repli vision) en priorité. |

---

## 18. Infrastructure et déploiement

| ID | Exigence |
|----|----------|
| INF-01 | Toute l'infrastructure GCP DOIT être décrite en Terraform dans `infra/`. |
| INF-02 | Ressources : Cloud Run (service `api`), Cloud Run Job (`worker`), Cloud Storage (bucket `runs`, bucket des exports de démonstration), Firestore (mode natif), Pub/Sub (topics du §15), Cloud Scheduler (reprise des étapes planifiées), Secret Manager (clés DeepSeek et clés Langfuse), Artifact Registry, Firebase Hosting, Firebase Authentication, budget et alertes. |
| INF-03 | La région DOIT être `europe-west1` ou `europe-west9` pour toutes les ressources, sauf Vertex AI (modèles gérés : région `global`, seule disponible pour DeepSeek-V4.1-Flash). |
| INF-04 | Les images `api` et `worker` DOIVENT être distinctes. L'image `api` NE DOIT PAS embarquer Docling ni Tesseract. |
| INF-05 | Le service `api` DOIT être configuré avec `min-instances = 0`. |
| INF-06 | Le worker DOIT disposer d'au moins 4 Gio de mémoire. |
| INF-07 | Un fichier `docker-compose.yml` DEVRAIT permettre d'exécuter localement l'API, le worker et les émulateurs Firebase. |
| INF-08 | La CI/CD DOIT être réalisée avec GitHub Actions : lint, typage et tests à chaque push ; build, déploiement en environnement de test puis en production à chaque fusion sur `main`. |
| INF-09 | Les comptes de service DOIVENT suivre le principe du moindre privilège. |

---

## 19. Exigences non fonctionnelles

### 19.1 Coût

| ID | Exigence |
|----|----------|
| NFR-01 | Le coût total d'exploitation DOIT rester inférieur à 20 €/mois en usage nominal (hors pic d'usage volontaire). |
| NFR-02 | Des alertes budgétaires GCP DOIVENT être configurées à 50 %, 80 % et 100 % de 20 €. |
| NFR-03 | Les visites des documents de démonstration NE DOIVENT générer aucun appel à l'API ni à un modèle. |

### 19.2 Performance

| ID | Exigence |
|----|----------|
| NFR-10 | La page d'accueil publique et le lecteur de démonstration DEVRAIENT s'afficher en moins de 2 secondes (LCP) sur une connexion standard. |
| NFR-11 | Les routes de l'API hors traitement DEVRAIENT répondre en moins de 500 ms au P90, hors démarrage à froid. |
| NFR-12 | Le traitement d'un document natif de 300 pages en mode `now` DEVRAIT se terminer en moins de 20 minutes. |

### 19.3 Sécurité

| ID | Exigence |
|----|----------|
| NFR-20 | L'accès aux artefacts DOIT se faire par URL signées à durée limitée (15 minutes). |
| NFR-21 | Les règles de sécurité Firestore et Cloud Storage DOIVENT interdire tout accès direct depuis le client, hors données de démonstration publiques. |
| NFR-22 | La taille maximale d'un PDF téléversé DOIT être configurable (200 Mio par défaut). |

### 19.4 Droits

| ID | Exigence |
|----|----------|
| NFR-30 | Seuls les documents `is_demo: true` et `rights_level` égal à `public_domain` ou `licensed` DOIVENT être accessibles au `viewer`. |
| NFR-31 | Le texte intégral et les chunks d'un document `copyrighted` NE DOIVENT être accessibles qu'à son propriétaire et à l'`admin`. |
| NFR-32 | Une demande d'ingestion d'un `tester` DOIT comporter une déclaration de droits horodatée. |
| NFR-33 | La suppression automatique des PDF sources après un délai configurable PEUT être activée. |

### 19.5 Observabilité

| ID | Exigence |
|----|----------|
| NFR-40 | Les journaux DOIVENT être structurés en JSON et contenir `slug`, `version`, `job_id` et `step` quand ils sont applicables. |
| NFR-41 | Le tableau de bord DOIT présenter : documents par statut, durée par étape, taux d'erreur, pages traitées, proportion de pages en repli vision, proportion d'entrées de TDM corrigées manuellement, coût par document, par modèle et par mois. |

### 19.6 Qualité et tests

| ID | Exigence |
|----|----------|
| QA-01 | Le développement DOIT suivre une démarche TDD : les tests d'une exigence DOIVENT être écrits avant son implémentation. |
| QA-02 | Chaque exigence testable DOIT être couverte par au moins un test qui cite son identifiant. |
| QA-03 | La couverture du code de `delonghi.core` DOIT être d'au moins 85 %. |
| QA-04 | Un corpus de référence DOIT être constitué dans `tests/corpus/` avec au minimum : un PDF natif français avec signets ; un PDF natif anglais sans signets ; un PDF scanné français ; un PDF arabe scanné sans signets ; un PDF avec TDM en fin de volume ; un PDF avec pages liminaires en chiffres romains et décalage de pagination. Tous DOIVENT être libres de droits. |
| QA-05 | Les sorties attendues du corpus (tests golden) DOIVENT être versionnées dans `tests/golden/`. |
| QA-06 | Les appels aux modèles DOIVENT être enregistrés puis rejoués dans les tests (cassettes). Les tests NE DOIVENT effectuer aucun appel réseau, sauf ceux marqués `@pytest.mark.live`. |
| QA-07 | Le code DOIT passer `ruff` (lint et format) et `mypy --strict` sur `delonghi.core`. |
| QA-08 | *Supprimée en v1.22.0.* |
| QA-09 | Une évaluation des résumés DOIT être maintenue dans `benchmarks/summaries/` : fidélité et couverture par LLM juge, comparaison avec une base extractive, échantillonnage humain. Les scores DOIVENT être publiés dans Langfuse (OBS-15). |

---

## 20. Décisions d'architecture

Le détail de chaque décision figure dans `docs/adr/`. Toute nouvelle décision structurante DOIT faire l'objet d'un ADR.

| ID | Décision | Statut |
|----|----------|--------|
| DEC-01 | Architecture ports et adaptateurs, noyau sans dépendance GCP | Acceptée |
| DEC-02 | Dépôt exécutable (uv, Docker), pas de bibliothèque publiée | Acceptée |
| DEC-03 | API directe de DeepSeek pour les LLM, en local comme dans le cloud | Acceptée |
| DEC-04 | DeepSeek-OCR via Vertex AI (us-central1) pour la vision, Gemini en option | Remplacée par DEC-23 |
| DEC-05 | Docling + Tesseract pour l'extraction, modèle de vision en repli | Acceptée |
| DEC-06 | Cloud Storage pour les fichiers, Firestore pour l'état | Acceptée |
| DEC-07 | Cloud Run (service + jobs), Pub/Sub, Cloud Scheduler | Acceptée |
| DEC-08 | TDM en deux tours : brouillon puis vérification approximative | Acceptée |
| DEC-09 | Plan de résumés par LLM, sans embeddings, avec invariants vérifiés par le code | Acceptée |
| DEC-10 | Résumés dans la langue d'origine, traductions séparées destinées à l'indexation | Acceptée |
| DEC-11 | Chunking hybride unique (512 / 64, titres injectés) dans les limites des nœuds | Acceptée |
| DEC-12 | Slug ASCII translittéré + suffixe de hash | Acceptée |
| DEC-13 | Planification des étapes LLM des batchs aux heures creuses de DeepSeek | Acceptée |
| DEC-14 | Démo statique servie par Firebase Hosting | Acceptée |
| DEC-15 | Pas d'enjeu RGPD spécifique pour ce projet | Acceptée |
| DEC-16 | Suppression de l'extraction de citations et de contenu social | Acceptée |
| DEC-17 | Observabilité des appels aux modèles via Langfuse Cloud (offre Hobby, région Europe), derrière le port `Tracer` | Acceptée |
| DEC-18 | Prompts gérés dans le dépôt, sans la gestion de prompts de Langfuse | Acceptée |
| DEC-19 | Pipeline en deux séquences (analyse P0–P8, génération P9–P13) séparées par une validation humaine | Acceptée |
| DEC-20 | Traitement simplifié des articles et documents courts (pas de TDM, un seul résumé) | Acceptée |
| DEC-21 | Repli vision de P5 désactivé par défaut, pour réduire le coût | Acceptée |
| DEC-22 | Gabarits de prompts rendus avec Jinja2 (`StrictUndefined`) | Acceptée |
| DEC-23 | Vision par DeepSeek-V4.1-Flash géré sur Vertex AI (région `global`, point d'accès compatible OpenAI), modèle configurable | Acceptée |
| DEC-24 | Port `PdfReader` (adaptateur pypdfium2, XMP lu par recherche du paquet) et détection de langue heuristique, sans dépendance | Acceptée |
| DEC-25 | Images avec Pillow (WebP, redimensionnement, recadrage) ; OCR par le binaire `tesseract` en sous-processus | Acceptée |
| DEC-26 | Port `ImageProcessor` (adaptateur Pillow) pour les opérations d'image du noyau | Acceptée |
| DEC-27 | Port `Extractor` (adaptateur Docling) pour l'extraction de P5 ; l'OCR y est piloté par Docling lui-même, pas par le port `OcrEngine` | Acceptée |
| DEC-28 | `rapidfuzz` autorisé comme dépendance pure du noyau pour la correspondance approximative de P6, sans port dédié | Acceptée |
| DEC-29 | `tiktoken` (`cl100k_base`) autorisé comme dépendance pure du noyau pour le comptage de tokens (P7, P9), sans port dédié | Acceptée |
| DEC-30 | `lxml` autorisé comme dépendance pure du noyau pour la validation RelaxNG de l'export TEI (P13), sans port dédié | Acceptée |
| DEC-31 | Déclenchement des Cloud Run Jobs par souscription Pub/Sub push vers une route interne de l'API (API-06) appelant `jobs:run` avec des overrides ; Eventarc écarté faute de vérifiabilité | Acceptée |
| DEC-32 | Routage du front par React Router (`react-router-dom`), routes déclarées dans un unique module ; le chargement des données reste hors des écrans, pour que les écrans accessibles au `viewer` puissent être servis par des JSON statiques (UI-03) | Acceptée |
| DEC-33 | Extraction de P5 par tranches de pages (ARCH-43) : le port `Extractor` gagne une plage de pages facultative, les pages reviennent avec leur numérotation du document (comme le `page_range` de Docling, de sorte que la fusion soit une concaténation et qu'aucun décalage ne soit possible aux jointures), le seuil est aussi la taille de tranche (`steps.extract.max_pages_per_slice`, 300 par défaut), et l'échec d'une tranche fait échouer l'étape sans reprise, les tranches étant fusionnées en mémoire puis écrites en une fois | Acceptée |
| DEC-34 | Statut d'un job dérivé des statuts de ses étapes par une seule fonction du noyau, la valeur enregistrée n'étant qu'un cache au service du filtre `list_jobs(status=…)` ; transitions propres au job écartées | Acceptée |
| DEC-35 | Révision de P0-03 et P0-07 : le port `PdfReader` gagne une méthode de détection de la visibilité de la couche texte (mode de rendu), pour distinguer une page nativement composée d'une page océrisée malgré une couche texte présente ; les pages blanches (ni texte exploitable ni image notable) sont exclues du calcul de la proportion native/scanné | Acceptée |

---

## 21. Points ouverts

Chaque point ouvert a une valeur par défaut appliquée tant qu'il n'est pas tranché.

| ID | Question | Valeur par défaut |
|----|----------|-------------------|
| OPEN-01 | Langues cibles de traduction par défaut | Langues de {`fra`, `eng`, `ara`} différentes de la langue principale |
| OPEN-02 | Nom définitif du projet | « Delonghi » (nom de code) |
| OPEN-03 | *Résolu en v1.20.1 : trois documents du domaine public — français : « Le Tour du monde en quatre-vingts jours » (Jules Verne, Wikisource) ; anglais : « Alice's Adventures in Wonderland » (Lewis Carroll, édition scannée de 1898, archive.org) ; arabe : « مقدمة ابن خلدون » (Ibn Khaldoun, édition scannée 1909-1910, Wikisource arabe).* | — |
| OPEN-04 | *Résolu en v1.1.0 par SEQ-02 : la validation humaine s'applique à tous les documents.* | — |
| OPEN-05 | Comportement en fin de fenêtre creuse | `finish_step` |
| OPEN-06 | Identifiants exacts des modèles DeepSeek et grille tarifaire en vigueur | À vérifier lors de la création de `config/pricing.yaml` |
| OPEN-07 | Longueur cible des résumés de partie (non précisée) | Environ 2 000 tokens, entre les unités (1 500) et le résumé général (2 500) |
| OPEN-08 | Résumé d'un article court : la cible de 2 500 tokens peut dépasser la longueur du texte lui-même | Plafond à 30 % du texte résumé (P9-09) |
| OPEN-09 | Quota Langfuse : unités consommées par document à mesurer (estimation : 200 à 400) | `sample_rate: 1.0`, réévalué après les premiers batchs (OBS-18) |

---

## 22. Historique

| Version | Date | Auteur | Modifications |
|---------|------|--------|---------------|
| 1.0.0 | 2026-11-26 | H. AL SAIED | Version initiale de référence, issue des spécifications de conception v0.1 et v1.0 |
| 1.1.0 | 2026-11-28 | H. AL SAIED | Ajout de l'observabilité Langfuse (port `Tracer`, §17.2, OBS-01 à OBS-18) ; pipeline en deux séquences avec validation humaine (§5.3, SEQ) ; traitement des articles (P3-08 à P3-10) ; `original_publication_year` ; analyse des dernières pages conditionnelle (P1-02) ; suppression de P2-06 ; conservation des notes, images, tableaux et figures par page (P5) ; repli vision désactivé par défaut (P5-08) ; longueurs des résumés en tokens (P9-06) |
| 1.1.1 | 2026-11-29 | H. AL SAIED | Clarification : clé `limits.max_upload_mb` dans la configuration de référence (NFR-22) ; réordonnancement des lignes P5 et P9 |
| 1.2.0 | 2026-11-30 | H. AL SAIED | Suppression de la découpe d'une page double parmi les rectifications de couverture (P2-04, UI-15) et du PDF à couverture en page double dans le corpus de référence (QA-04) ; le recadrage reste disponible |
| 1.3.0 | 2026-11-30 | H. AL SAIED | Nouvelles tentatives : 3 reprises après l'appel initial (STEP-08, `retries.max_attempts: 4`) ; estimation approximative des tokens admise (AI-05) ; génération Langfuse explicite pour DeepSeek, sans l'intégration du client OpenAI (OBS-09) ; gabarits de prompts en Jinja2 (DEC-22, ADR-022) |
| 1.4.0 | 2026-11-30 | H. AL SAIED | Tableau des transitions d'états du document (SEQ-12, §5.3) ; dossiers d'étape alignés sur l'arborescence de NAM-10 (STEP-02) ; langue principale indéterminée signalée au lieu d'être traduite (P11-03) ; définition d'un titre XMP exploitable (NAM-02) |
| 1.5.0 | 2026-11-30 | H. AL SAIED | Vision : DeepSeek-OCR (`deepseek-ocr-maas`) ne figure plus parmi les modèles gérés de Vertex AI ; remplacement par DeepSeek-V4.1-Flash (`deepseek-v4.1-flash-maas`, région `global`) via le point d'accès compatible OpenAI (AI-02, ARCH-23, P5-08, OBS-10, INF-03, QA-08, §10, DEC-23 remplaçant DEC-04, ADR-023) |
| 1.6.0 | 2026-11-30 | H. AL SAIED | Ajout du port `PdfReader` (ARCH-33, §4.2) pour la lecture et le rendu des PDF hors du noyau ; DEC-24 et ADR-024 (pypdfium2, XMP par recherche du paquet, détection de langue heuristique pour P0-05) |
| 1.6.1 | 2026-11-30 | H. AL SAIED | Décision DEC-25 et ADR-025 : Pillow pour les images des adaptateurs, Tesseract appelé par son binaire ; aucun changement de comportement |
| 1.7.0 | 2026-11-30 | H. AL SAIED | P1-06 : deux appels au modèle léger au plus (premières pages, puis dernières pages si P1-02 l'exige), pour rendre P1-02 applicable d'après la classification |
| 1.8.0 | 2026-11-30 | H. AL SAIED | Ajout du port `ImageProcessor` (ARCH-34, §4.2) pour les rendus et rectifications de couverture (P2) ; DEC-26 et ADR-026 |
| 1.9.0 | 2026-12-01 | H. AL SAIED | Ajout du port `Extractor` (ARCH-35, §4.2) pour l'extraction Docling de P5 ; précision : l'OCR de P5 est piloté par Docling lui-même (`TesseractCliOcrOptions`), pas par le port `OcrEngine` (réservé à P1) ; DEC-27 et ADR-027, ADR-025 précisé en conséquence |
| 1.10.0 | 2026-12-01 | H. AL SAIED | `rapidfuzz` (requis par P6-01) autorisé comme dépendance pure du noyau, au même titre que `pyyaml`/`jinja2`/`anyascii`, sans port dédié ; DEC-28 et ADR-028 |
| 1.11.0 | 2026-12-01 | H. AL SAIED | `tiktoken` (`cl100k_base`, requis par P7-05) autorisé comme dépendance pure du noyau pour le comptage de tokens, sans port dédié ; DEC-29 et ADR-029 |
| 1.11.1 | 2026-12-01 | H. AL SAIED | Correction (sans changement de comportement) : la section P8 citait `tree.json` comme seule entrée, alors que P8-01 a besoin du texte propre de chaque nœud (absent de `tree.json`, qui ne porte que des bornes de caractères) ; `docling.json` ajouté à la liste des entrées de P8 |
| 1.12.0 | 2026-12-03 | H. AL SAIED | `lxml` (requis par P13-05) autorisé comme dépendance pure du noyau pour la validation RelaxNG de l'export TEI, sans port dédié ; DEC-30 et ADR-030 |
| 1.13.0 | 2026-12-07 | H. AL SAIED | Configuration par défaut modifiable par l'`admin` persistée comme entité `AdminDefaults` singleton dans `StateStore` (DATA-13, DATA-11 et §14.2 étendus), nécessaire à `GET`/`PUT /admin/config` (§12) ; précédence de fusion précisée (référence < `AdminDefaults` < preset < requête) ; les presets restent des fichiers (CFG-05), non modifiables par l'API ; suit ADR-006, sans nouvel ADR |
| 1.14.0 | 2026-12-07 | H. AL SAIED | Déclenchement des Cloud Run Jobs par souscription Pub/Sub push vers une route interne de l'API appelant `jobs:run` (DEC-31, ADR-031) : nouvelle exigence API-06 (jeton OIDC du compte de service de la souscription, jamais de jeton Firebase, aucune étape exécutée, traitement idempotent), route `POST /internal/pubsub/{event}` ajoutée au §12, et API-02 amendée pour renvoyer à cette exception — un jeton OIDC Google n'étant pas un jeton Firebase, le mécanisme la contredisait tel qu'écrit |
| 1.15.0 | 2026-12-08 | H. AL SAIED | Champ `request` sur `steps[]` (§14.2) et nouvelle exigence SCH-10 : une étape différée DOIT être reprise avec les paramètres de la demande qui l'a créée. Sans support de données, SCH-03 (report obligatoire d'une étape appelant un modèle en heures pleines), SCH-05 (reprise par Cloud Scheduler) et P11-07 (traduction d'un nœud vers une langue et un profil choisis) étaient satisfaisables séparément mais pas ensemble : une traduction ponctuelle demandée sur un job `off_peak` perdait sa cible au report et facturait une passe complète vers les langues par défaut |
| 1.16.0 | 2026-12-08 | H. AL SAIED | UI-01 nomme React Router parmi les briques du front et exige qu'un écran du §16.2 soit atteignable par une URL propre ; DEC-32 et ADR-032. Le routage était déjà présupposé par UI-02 (monopage hébergée, donc URL de lecteur partageable et rechargeable) et par UI-03 (séparation des écrans accessibles au `viewer`), sans qu'aucune exigence ne le dise. Sans suppression. |
| 1.17.0 | 2026-12-08 | H. AL SAIED | Routes de lecture des batchs au §12 (`GET /batches`, `GET /batches/{id}`) et nouvelle exigence SEQ-13 : l'API DOIT permettre de lister les batchs et les documents d'un batch avec leur état et leurs alertes, la liste étant dérivée des jobs partageant le même `batch_id` (§14.2), un batch n'étant pas une entité persistée. Sans ces lectures, la validation groupée de SEQ-10 et l'écran de revue de batch d'UI-22 étaient inatteignables : `batch_id` n'existe que sur `IngestionJob`, aucune route ne liste les jobs et `GET /books` n'a aucun filtre, de sorte que `POST /batches/{id}/validate`, déjà implémentée, n'était accessible qu'avec un `batch_id` connu de la seule réponse de `POST /batches`. SEQ-10 et UI-22 inchangées : leur support manquait, pas leur énoncé. Sans suppression, sans changement du contrat de données, sans nouvel ADR (suit ADR-019 et ARCH-42). |
| 1.18.0 | 2026-12-09 | H. AL SAIED | DEC-33 et ADR-033 : extraction de P5 par tranches de pages, ARCH-43 étant un « PEUT » désormais exercé (T-054). **Aucune exigence modifiée** — ARCH-43 est inchangée, et ARCH-35 décrit le port `Extractor` par son rôle, sans sa signature, que portait ADR-027 ; ce dernier est annoté d'un renvoi vers ADR-033, qui l'étend sans le remplacer. Sans suppression, sans changement du contrat de données. Au passage : l'ordre des lignes 1.16.0 et 1.17.0 de cet historique, inversé en v1.17.0, est rétabli. |
| 1.19.0 | 2026-12-09 | H. AL SAIED | Nouvelles exigences SEQ-14 et SEQ-15 : le statut d'un `IngestionJob` DOIT refléter l'avancement de sa séquence courante, dérivé des statuts de ses étapes, et NE DOIT PAS être maintenu par des transitions propres, la valeur enregistrée n'étant qu'un cache au service du filtre `list_jobs(status=…)`. Aucune exigence ne couvrait le statut au niveau du job : le §12 décrivait la route en prose, le §14.2 listait le champ, de sorte que les 25 tests de T-056 citaient SEQ-12 « par analogie » et chargeaient sa ligne de traçabilité de tests qui ne la vérifient pas, SEQ-12 portant sur l'état du *document*. SEQ-14 tranche en outre le cas d'une étape `review` : terminée au sens du §5.1, elle ne retient pas le job — ce que la dérivation ne fait pas encore (T-065). DEC-34 et ADR-034. Renvoi du §0.3 vers l'historique corrigé (§22 et non §20). Sans suppression, sans changement du contrat de données : le champ `status` et son énumération sont inchangés. |
| 1.20.0 | 2026-12-09 | H. AL SAIED | Nouvelle exigence SEQ-16 et route `GET /books/{slug}/jobs` au §12 : l'API DOIT permettre de lister les jobs d'un document, du plus récent au plus ancien. Le §12 n'exposait que `GET /jobs/{id}`, de sorte que le `job_id` n'apparaissait que dans la réponse de `POST /jobs` (ou dans `BatchCreated.jobs[]`) et que l'écran de suivi des jobs d'UI-20, livré par T-049, était inatteignable dès cette réponse perdue ; `Book` ne porte aucun identifiant de job, et c'est juste, une réingestion créant une version (NAM-12). C'est le même manque que SEQ-13 a comblé pour les batchs en v1.17.0, réparé de la même façon : par la relation réelle (les jobs **d'un document**) plutôt que par une liste globale `GET /jobs`, surtout utile à un `admin` et déjà couverte par les indicateurs d'UI-21 et NFR-41. UI-20 et ROLE-13 inchangées : leur support manquait, pas leur énoncé. Sans suppression, sans changement du contrat de données, sans nouvel ADR : le port `StateStore.list_jobs` accepte déjà `slug=` (ARCH-21). Débloque T-061, dont le second point — le regroupement des étapes par séquence — reste ouvert. |
| 1.20.1 | 2026-12-14 | H. AL SAIED | OPEN-03 tranché : trois documents de démonstration du domaine public retenus (français, anglais, arabe), détaillés avec leur source au §21. Débloque T-064. Clarification sans changement de comportement : le mécanisme de publication (`is_demo`, `rights_level`, `build_demo.py`, `core.visibility`) existait déjà depuis T-051 ; seul le choix des titres restait ouvert. |
| 1.21.0 | 2026-12-15 | H. AL SAIED | Révision de P0-03 et P0-07, décidée pour lever les trois `xfail` du corpus de référence (T-016, T-053) : une couche texte DOIT désormais être imprimable à au moins 80 % pour être exploitable (P0-03), une page dont la couche exploitable est intégralement rendue invisible (mode de rendu, une page océrisée) ne compte plus comme page à couche texte native, et les pages blanches (ni texte exploitable ni image couvrant plus de 1 % de la surface) sont exclues du calcul de la proportion native/scanné (P0-07). DEC-35 et ADR-035 : le port `PdfReader` gagne une méthode de détection de visibilité, en complément d'ADR-024. Sans suppression, sans changement du contrat de données existant : `Diagnosis` et `PageDiagnosis` ne font que gagner des champs. |
| 1.22.0 | 2026-12-15 | H. AL SAIED | Suppression de QA-08 : le projet renonce à la vérification et à la comparaison des moteurs OCR (Tesseract, DeepSeek-V4.1-Flash, Gemini), sur demande explicite de l'humain. T-031 est annulé : `benchmarks/ocr/` et `tests/unit/ocr_benchmark/` sont retirés. Le choix de Tesseract comme moteur par défaut et du repli vision optionnel (ADR-005, ADR-021, ADR-023) n'est pas remis en cause, seule sa mesure comparative disparaît. |
