> **Note** : ce document explique les raisons des choix de conception. Il est antérieur à `SPEC.md` v1.1.0.
> En cas de divergence, **`SPEC.md` fait foi**. Principaux écarts depuis cette version : observabilité Langfuse (port `Tracer`),
> pipeline en deux séquences avec validation humaine, traitement simplifié des articles, repli vision désactivé par défaut,
> longueurs de résumés en tokens, conservation des notes, images, tableaux et figures par page.

# Delonghi — Spécification v1.0

> **Statut** : version consolidée après la relecture de la v0.1.
> **Auteur** : Hazem AL SAIED (avec l'aide de Claude)
> **Date** : 26 novembre 2026
> **Nom** : « Delonghi » est un nom de code. C'est aussi le nom d'une marque connue d'électroménager : à remplacer avant toute publication publique.

---

## Comment lire ce document

Cette spécification est **pédagogique**. Pour chaque décision importante :

- **Choix** : ce qui est retenu.
- **Pourquoi** : les arguments qui l'emportent dans notre contexte (projet personnel, vitrine CV, budget de 20 €/mois, apprentissage de GCP).
- **Alternatives** : ce qu'on aurait pu faire, et pourquoi on ne le fait pas.

Les encadrés **« À valider »** signalent les points qui restent ouverts. Le §18 les regroupe.

---

## Journal des changements (v0.1 → v1.0)

| Sujet | v0.1 | v1.0 | Raison |
|-------|------|------|--------|
| Accès aux LLM | Tout via Vertex AI | **API directe de DeepSeek** par défaut, en local comme dans le cloud. Vertex AI pour la vision (DeepSeek-OCR) et en option (Gemini, Claude) | Utiliser DeepSeek même en local, profiter de ses heures creuses |
| Mode hors ligne (Ollama) | Option envisagée | **Retiré** | Le mode local appelle les API |
| Distribution | `pip install delonghi` | **Dépôt exécutable** (uv, scripts, Docker), pas de bibliothèque publiée | Pas nécessaire pour le projet |
| Nommage | Identifiant opaque | **Slug ASCII translittéré + hash** pour tous les artefacts | Stockage lisible et conventionnel |
| Début du pipeline | Diagnostic puis extraction | **Pré-analyse LLM des pages liminaires**, puis couverture, métadonnées et TDM **avant** l'extraction du contenu | Traiter d'abord les pages « spéciales » |
| Table des matières | Cascade en un tour | **Deux tours** : brouillon, puis vérification approximative (fuzzy), avec décalage de pagination et types de numérotation | Fiabilité |
| TDM en arabe sans signets | Lecture textuelle | **Méthode visuelle** (capture d'écran + modèle de vision) | L'OCR de l'arabe est peu fiable |
| Correction de la TDM | Édition simple | **Écran avec les images des pages de TDM** à côté de la saisie du LLM | Correction à l'œil, rapide |
| Couverture | Rectifications simples | Ajout de **« couper une page double »** et du choix d'une page décalée, sans traitement automatique | Cas rares, traités par l'interface |
| Métadonnées | Extraction puis génération | **Explicites** (extraites des premières pages, enrichies par OpenLibrary) et **implicites ou thématiques** (générées à partir de la TDM et des entités du résumé général) | Clarification |
| Unités de résumé | Seuils de tokens fixes | **Planificateur LLM** qui analyse la TDM et le nombre de tokens de chaque nœud, avec garde-fous | Respecter la logique du livre |
| Regroupement des petites sections | Non précisé | **Par LLM**, sans embeddings | Pas d'embeddings dans le projet |
| Traduction | Option sur les résumés | **Étape dédiée** : titres, TDM et résumés traduits **pour nourrir un index**. Profils de traduction et glossaires. Règle des noms propres | Index multilingue |
| OCR de repli | Gemini ou DeepSeek-OCR | **DeepSeek-OCR** (Vertex AI, us-central1), Gemini en option | « DeepSeek partout où c'est possible » |
| Chunking | Plusieurs options | **Une seule stratégie hybride** : dans les limites des sections, 512 tokens, 64 de recouvrement, titres injectés | Suffisant pour un re-ranking ultérieur (cross-encoder, ColBERT) |
| Coûts | Coût estimé dans le tableau de bord | **Registre de tokens par livre**, par étape et par modèle, avec le tarif appliqué | Transparence et maîtrise du budget |
| Batch | Exécution immédiate | **Étapes LLM planifiées aux heures creuses** de DeepSeek | Réduire le coût |
| Extraction de citations et de contenu social (F10) | Présente | **Supprimée** | Hors périmètre |
| Export | JSON, JSONL, Markdown | **+ XML TEI** | Standard des humanités numériques |
| RGPD | Section dédiée | **Hors enjeu** (décision du projet) | Projet personnel |

---

## Sommaire

1. Vision et contexte
2. Principes directeurs
3. Utilisateurs et rôles
4. Parcours utilisateurs
5. Architecture d'ensemble
6. Nommage et organisation des artefacts
7. Le pipeline, étape par étape
8. Le contrat de données
9. Front-end
10. Choix technologiques argumentés
11. Les fournisseurs d'IA et leurs coûts
12. Déploiement GCP et budget
13. Multilinguisme et arabe
14. Droit d'auteur et transparence
15. Qualité : tests, évaluation, benchmark
16. Observabilité
17. La vitrine recruteurs
18. Roadmap, risques et questions ouvertes
19. Glossaire

---

## 1. Vision et contexte

### 1.1 Le problème

Un livre en PDF est un objet « plat » : des pages, du texte ou des images de texte, sans structure exploitable par une machine. Pour le résumer, le relier à d'autres livres ou le rendre interrogeable, il faut d'abord le **transformer en données structurées**. C'est le rôle d'un **pipeline d'ingestion documentaire**.

### 1.2 Ce que fait Delonghi

Pour chaque PDF, Delonghi produit :

- une **couverture** ;
- des **métadonnées explicites** (titre, auteurs, éditeur, année, ISBN…) extraites des premières pages et enrichies par OpenLibrary ;
- une **table des matières vérifiée** et la **structure hiérarchique** du livre ;
- le **contenu** propre (texte, tableaux, notes) ;
- des **résumés** à plusieurs niveaux, dans la langue du livre ;
- des **métadonnées implicites** : thèmes, sujets, entités nommées, zones géographiques ;
- des **traductions** des titres, de la TDM et des résumés, destinées à un index multilingue ;
- des **chunks** prêts à être indexés ;
- des **exports** : JSON, JSONL, Markdown, XML TEI ;
- un **registre de consommation** : tokens, modèles et coût.

### 1.3 La vision plus large

Delonghi est la **brique d'ingestion** d'un futur **réseau social de communautés thématiques**, sur le modèle de Reddit, construit autour d'une bibliothèque de livres parsés et structurés. La plateforme consommera les données produites par Delonghi (structure, résumés, métadonnées, chunks, traductions) pour les indexer et les exploiter.

```
┌────────────────────┐   contrat de données   ┌──────────────────────────────┐
│  Delonghi          │ ─────────────────────▶ │  Plateforme sociale (futur)  │
│  (ingestion)       │  structure, résumés,   │  index multilingue,          │
│                    │  métadonnées, chunks,  │  communautés, contenus       │
│                    │  traductions           │                              │
└────────────────────┘                        └──────────────────────────────┘
```

**Conséquence de conception majeure** : les sorties de Delonghi suivent un **schéma stable et versionné** (§8).

### 1.4 Les trois objectifs

| # | Objectif | Ce que ça implique |
|---|----------|--------------------|
| 1 | **Vitrine recruteurs** : un lien sur le CV qui convainc | Accès public sans compte, démo immédiate, dépôt public propre |
| 2 | **Brique de la plateforme** | Contrat de données rigoureux, identifiants stables, index multilingue possible |
| 3 | **Apprentissage** (GCP, Claude Code, spec-driven development) | Services GCP utilisés pour de vrai, infra as code, TDD |

En cas de conflit, **la vitrine l'emporte pour la V1**.

### 1.5 Hors périmètre de la V1

- **Pas d'indexation ni d'embeddings** : Delonghi s'arrête aux chunks et aux traductions. La plateforme indexera.
- **Pas de recherche dans le contenu** dans l'interface (seulement des filtres sur les métadonnées).
- **Pas d'extraction de citations** ni de contenu pour le réseau social.
- **Pas de traduction du texte intégral** des livres : seuls les titres, la TDM et les résumés sont traduits.
- **Pas de numérisation de livres papier**.
- **Pas de bibliothèque Python publiée** : le projet est un dépôt exécutable.

---

## 2. Principes directeurs

1. **Le noyau d'abord, le cloud ensuite.** Tout le pipeline tourne en local en ligne de commande. Le cloud est une enveloppe autour du même code.
2. **Une étape = un module indépendant**, lançable seul, avec des entrées et des sorties fichiers.
3. **Chaque artefact intermédiaire est conservé**, sous un nommage conventionnel (§6). On peut relancer une étape sans refaire les précédentes.
4. **Les tests avant le code** (TDD), avec un corpus de PDF de référence.
5. **Le déterministe avant le LLM.** Signets, XMP, ISBN, comptage de tokens, recherche approximative : tout ce qui peut être calculé sans LLM l'est. Le LLM sert à comprendre, à classer et à rédiger.
6. **Le LLM propose, le calcul vérifie, l'humain tranche.** C'est le cas typique de la TDM : brouillon par le LLM, vérification approximative, correction à l'œil dans l'interface.
7. **DeepSeek partout où c'est possible**, pour les LLM comme pour l'OCR de repli. Les autres fournisseurs sont des options.
8. **Provenance et confiance partout.** Chaque information sait d'où elle vient et avec quel niveau de confiance.
9. **Chaque token est compté.** Chaque appel à un modèle est enregistré avec son coût.
10. **Bas coût par construction** : passage à zéro quand l'application est inutilisée, heures creuses pour les batchs.

---

## 3. Utilisateurs et rôles

### 3.1 Les cinq rôles (cumulatifs)

| Rôle | Qui | Ce qu'il peut faire |
|------|-----|---------------------|
| **Viewer** | Un recruteur, un curieux | Voir tous les panels en lecture seule, sur les livres de démo. **Sans compte.** |
| **Tester** | Un utilisateur inscrit | Déposer un PDF et une configuration. L'ingestion démarre **après validation d'un Admin**. |
| **OneShot user** | Un utilisateur de confiance | Lancer directement une ingestion d'un document. |
| **Batch user** | Un utilisateur avancé | Lancer des ingestions en lot. |
| **Admin** | Toi | Gérer les utilisateurs, valider les demandes, gérer les configurations par défaut, les profils de traduction et les glossaires. |

### 3.2 Matrice des droits

| Action | Viewer | Tester | OneShot | Batch | Admin |
|--------|:------:|:------:|:-------:|:-----:|:-----:|
| Voir les livres de démo | ✓ | ✓ | ✓ | ✓ | ✓ |
| Voir ses propres livres | — | ✓ | ✓ | ✓ | ✓ |
| Déposer une demande (soumise à validation) | — | ✓ | ✓ | ✓ | ✓ |
| Lancer une ingestion One Shot | — | — | ✓ | ✓ | ✓ |
| Lancer une ingestion Batch | — | — | — | ✓ | ✓ |
| Modifier ses livres (métadonnées, couverture, TDM, plan de résumés) | — | ✓ | ✓ | ✓ | ✓ |
| Lancer la traduction des résumés d'un chapitre | — | — | ✓ | ✓ | ✓ |
| Créer ses profils de traduction et glossaires | — | — | ✓ | ✓ | ✓ |
| Voir le registre de consommation de ses livres | — | ✓ | ✓ | ✓ | ✓ |
| Valider ou refuser les demandes des Testers | — | — | — | — | ✓ |
| Gérer les utilisateurs, configurations et profils par défaut | — | — | — | — | ✓ |

> **Note sur les annotations** : le noyau initial parlait de « CRUD complet sur les annotations d'un document ». Après clarification, les **annotations désignent les métadonnées** (explicites et implicites). Le CRUD porte donc sur les métadonnées, via l'écran d'édition du livre.

### 3.3 Inscription et authentification

**Choix** : connexion avec Google (Firebase Authentication). Tout nouvel inscrit est **Tester**. L'Admin promeut les utilisateurs. Le Viewer n'a pas de compte.

**Pourquoi** : aucun mot de passe à gérer, gratuit à notre échelle, intégré à GCP. Le rôle Tester par défaut protège le budget.

**Alternatives** : email et mot de passe (plus de code et de responsabilités), inscription sur invitation seulement (un recruteur ne pourrait pas tester), Auth0 ou Keycloak (surdimensionnés).

### 3.4 Quotas

Quotas simples par rôle, configurables par l'Admin : demandes en attente, pages par mois, **coût LLM par mois**. Le registre de consommation (§7, étape T1) permet de les appliquer précisément.

---

## 4. Parcours utilisateurs

### 4.1 Le Viewer (le recruteur)

1. Il clique sur le lien du CV et arrive sur une page qui explique le projet en 30 secondes.
2. Il ouvre un livre de démo : PDF et contenu extrait côte à côte, TDM vérifiée, structure, résumés, métadonnées thématiques, traductions, chunks.
3. Il voit le **registre de consommation** du livre (tokens et coût par étape et par modèle) : c'est une preuve concrète de maîtrise des coûts.
4. Il trouve le lien vers le dépôt GitHub et l'architecture.

**Objectif : convaincre en moins de 2 minutes, sans compte.**

### 4.2 Le Tester

1. Connexion Google, dépôt d'un PDF, choix d'un preset et déclaration de droits.
2. Statut **en attente de validation**.
3. L'Admin valide (en ajustant éventuellement la configuration) ou refuse avec un motif.
4. Notification par email, suivi de la progression, consultation du résultat.

### 4.3 Le OneShot user

1. Dépôt et configuration, puis démarrage immédiat.
2. Suivi étape par étape.
3. **Points de contrôle** : vérification de la couverture, des métadonnées et surtout de la **TDM** sur l'écran dédié (images des pages de TDM à côté de la saisie du LLM).
4. Correction, puis relance des étapes en aval.

**Choix** : le pipeline s'exécute d'un coup, puis on corrige et on relance.

**Pourquoi** : un mode pas à pas (validation avant chaque étape) est plus précis mais beaucoup plus complexe. Comme chaque étape est relançable, on obtient presque le même contrôle.

**Option de configuration** : « pause après la TDM ». Le pipeline s'arrête après la vérification de la TDM (étape P6) et attend une validation humaine avant de segmenter et de résumer. C'est utile pour les livres difficiles, car une TDM fausse rend tout le reste faux.

### 4.4 Le Batch user

1. Upload multiple ou dossier Cloud Storage.
2. Configuration commune, avec surcharge possible par document.
3. Choix du **mode d'exécution des étapes LLM** : « heures creuses » (par défaut) ou « immédiat ».
4. Tableau de progression : un document par ligne, une étape par colonne. Les étapes LLM en attente de la fenêtre creuse affichent le statut **planifiée** et leur heure prévue.
5. Relance des documents en échec.

### 4.5 L'Admin

File des demandes, gestion des utilisateurs et des quotas, configurations et presets par défaut, profils de traduction et glossaires partagés, tableau de bord (coûts, temps, erreurs).

---

## 5. Architecture d'ensemble

### 5.1 Vue générale

```
                     ┌──────────────────────────────────────────┐
                     │              noyau delonghi              │
                     │   (Python pur, aucun import GCP)         │
                     │                                          │
                     │  étapes P0 … P13 (§7)                    │
                     │                                          │
                     │  ports : Storage, StateStore,            │
                     │          LLMProvider, VisionProvider,    │
                     │          OcrEngine, MetadataSource,      │
                     │          UsageLedger                     │
                     └───────┬───────────────────────┬──────────┘
                             │                       │
              ┌──────────────▼───────┐    ┌──────────▼──────────────────────┐
              │   Mode local         │    │   Mode cloud (GCP)              │
              │   CLI `delonghi`     │    │                                 │
              │   - dossier ./runs/  │    │  API FastAPI (Cloud Run)        │
              │   - SQLite           │    │  Worker (Cloud Run Jobs)        │
              │   - API DeepSeek     │    │  Cloud Scheduler (heures creuses)│
              │   - Vertex (vision)  │    │  Pub/Sub (événements)           │
              │   - Tesseract local  │    │  Cloud Storage + Firestore      │
              │   - OpenLibrary      │    │  API DeepSeek + Vertex (vision) │
              └──────────────────────┘    │  Front React (Firebase Hosting) │
                                          └─────────────────────────────────┘
```

**Point important** : les appels aux modèles sont **les mêmes en local et dans le cloud**. Seuls le stockage, l'état et l'orchestration changent.

### 5.2 Le noyau : ports et adaptateurs

**Choix** : une architecture « ports et adaptateurs » (hexagonale). Le noyau contient la logique métier et ne parle qu'à des interfaces. Des adaptateurs les implémentent pour chaque environnement.

| Port | Rôle | Adaptateur local | Adaptateur cloud |
|------|------|------------------|------------------|
| `Storage` | Lire et écrire les artefacts | Dossier `./runs/` | Cloud Storage |
| `StateStore` | État des jobs et des livres | SQLite | Firestore |
| `LLMProvider` | Modèles de langage (texte) | API DeepSeek (Gemini, Claude en option) | Idem |
| `VisionProvider` | Modèles de vision (pages en image) | DeepSeek-OCR via Vertex AI (Gemini en option) | Idem |
| `OcrEngine` | OCR classique | Tesseract installé localement | Tesseract dans l'image Docker |
| `MetadataSource` | Métadonnées externes | OpenLibrary (Google Books en option) | Idem |
| `UsageLedger` | Registre des tokens et des coûts | SQLite | Firestore |

**Pourquoi** :
- **Testabilité** : on teste le noyau avec de faux adaptateurs, sans réseau.
- **Portabilité** : le même code tourne sur ton portable et sur GCP.
- **Évolutivité** : changer de base ou de fournisseur revient à écrire un adaptateur.

**Alternatives** : un code couplé directement à GCP (rapide au début, impossible à tester sans cloud), ou un framework de pipeline comme Prefect ou Dagster (puissant mais lourd, à garder pour une V2).

### 5.3 Distribution : un dépôt exécutable, pas une bibliothèque

**Choix** : le projet est un **dépôt** géré avec **uv**. On l'exécute avec `uv run delonghi …` ou via l'image Docker. Il n'est pas publié comme bibliothèque Python.

**Pourquoi** : publier une bibliothèque impose une API publique stable, un versionnement sémantique et une gestion des dépendances système (Tesseract n'est pas installable par pip). Ce travail n'apporte rien aux objectifs du projet. L'image Docker règle la question des dépendances système.

**Installation locale** :
```bash
git clone <dépôt> && cd delonghi
uv sync                         # dépendances Python (dont Docling)
# Tesseract : installation système (apt, brew) avec les langues fra, eng, ara
cp .env.example .env            # clés : DeepSeek, GCP (pour la vision), OpenLibrary n'en demande pas
uv run delonghi --help
```

Ou, sans rien installer d'autre que Docker :
```bash
docker run --env-file .env -v $PWD/data:/data delonghi run /data/livre.pdf
```

### 5.4 La CLI

```bash
# Pipeline complet (One Shot)
delonghi run livre.pdf --config config.yaml

# Batch sur un dossier
delonghi batch ./pdfs/ --config config.yaml [--llm-schedule off-peak|now]

# Une seule étape
delonghi step toc-draft livre.pdf
delonghi step summarize --book al-hurriyya-wa-al-dawla-3f9a2c1b

# Voir les artefacts d'un livre (à partir du PDF ou de son slug)
delonghi artifacts livre.pdf
delonghi artifacts al-hurriyya-wa-al-dawla-3f9a2c1b --step toc-verified --open

# Voir la consommation d'un livre
delonghi usage al-hurriyya-wa-al-dawla-3f9a2c1b

# Traduire les résumés d'un chapitre avec un profil
delonghi translate al-hurriyya-wa-al-dawla-3f9a2c1b --node c03 --to fra --profile philo-politique
```

Exemple de sortie de `delonghi artifacts` :
```
al-hurriyya-wa-al-dawla-3f9a2c1b  (source : الحرية والدولة.pdf, 312 pages)
version v1

 étape              statut   fichier                                 taille   date
 P0 ingest          done     00_ingest/diagnosis.json                 4 Ko    26/11 14:02
 P1 preanalysis     done     01_preanalysis/pages.json               12 Ko    26/11 14:03
 P2 cover           done     02_cover/cover.webp                     88 Ko    26/11 14:03
 P3 metadata        done     03_metadata/explicit.json                3 Ko    26/11 14:03
 P4 toc-draft       done     04_toc/draft.json                        9 Ko    26/11 14:04
 P5 extract         done     05_extract/docling.json                  6 Mo    26/11 14:21
 P6 toc-verified    review   06_toc/verified.json                    10 Ko    26/11 14:22
 P7 structure       pending  —
 …
```

**Choix** : **Typer**, cohérent avec FastAPI (même auteur, mêmes annotations de type).

### 5.5 Une seule configuration pour tout

**Choix** : un modèle **Pydantic** unique décrit la configuration. Il valide le `config.yaml` de la CLI et les requêtes de l'API, et génère le **JSON Schema** à partir duquel le front construit le panel de configuration.

**Pourquoi** : une option ajoutée au pipeline apparaît automatiquement partout, sans décalage entre l'interface et le backend.

```yaml
version: 1
languages: [fra, eng, ara]

models:
  light:   { provider: deepseek, model: deepseek-v4-flash }   # classement, planification
  strong:  { provider: deepseek, model: deepseek-v4-pro }     # résumés, traduction
  vision:  { provider: vertex,   model: deepseek-ocr-maas, region: us-central1 }
  # options : gemini (vertex), claude (vertex)

steps:
  preanalysis: { head_pages: auto, tail_pages: 8 }            # auto = 15, ou 23 au-delà de 300 pages
  cover:       { page: auto }
  metadata:    { enrich: [openlibrary] }
  toc:
    draft:     { strategy: cascade, visual_for: [ara], visual_fallback_min_score: 0.6 }
    verify:    { fuzzy_threshold: 85, pause_for_review: false }
  extract:
    ocr: { mode: auto, engine: tesseract, fallback: vision, min_confidence: 0.75 }
    remove_headers_footers: true
  summary_plan: { min_tokens: 1500, max_tokens: 12000 }
  summarize:   { model: strong, language: source }
  thematic:    { model: strong }
  translate:   { targets: auto, profile: default }            # auto = les autres langues parmi fra/eng/ara
  chunk:       { max_tokens: 512, overlap_tokens: 64, inject_titles: true }
  export:      { formats: [json, jsonl, markdown, tei] }

scheduling:
  llm_mode: off-peak                                           # batch : off-peak | now
```

### 5.6 Mode cloud : API, worker, planification, événements

```
 Front React ──HTTP──▶ API FastAPI (Cloud Run service)
                         │  auth, rôles, quotas, CRUD, création des jobs
                         ▼
                   Pub/Sub « ingestion.requested »
                         ▼
                   Worker (Cloud Run Job) ── exécute le noyau
                         │  étapes sans LLM coûteux : immédiatement
                         │  étapes LLM d'un batch en mode heures creuses :
                         │     statut « planifiée » dans Firestore
                         ▼
                   Cloud Scheduler (début de chaque fenêtre creuse)
                         │  relance les étapes planifiées
                         ▼
                   Pub/Sub « book.ingested », « book.updated »
                         ▼
                   (plateforme sociale, plus tard)
```

**Choix** : l'API ne fait jamais le traitement lourd. Elle crée le job et répond tout de suite. Le traitement est fait par des **Cloud Run Jobs**.

**Pourquoi** : une ingestion peut durer plus d'une demi-heure. Les Cloud Run Jobs sont faits pour les tâches longues, passent à zéro et se parallélisent (une tâche par document, ou par tranche de pages).

**Alternatives** : Cloud Tasks (moins adapté aux tâches très longues), Cloud Workflows (orchestration déclarative, candidat pour une V2), une VM permanente (coût continu), Celery + Redis (Redis à héberger en continu). LangGraph et Google ADK sont faits pour des agents qui choisissent leurs actions. Notre pipeline est déterministe, il n'en a pas besoin.

---

## 6. Nommage et organisation des artefacts

### 6.1 Le slug du livre

**Choix** : chaque PDF reçoit un identifiant lisible et conventionnel, le **slug** :

```
{titre-translittéré-en-ascii}-{8 premiers caractères du hash SHA-256 du fichier}
```

Exemples :
- `الحرية والدولة.pdf` → `al-hurriyya-wa-al-dawla-3f9a2c1b`
- `De la démocratie en Amérique (Tome 1).pdf` → `de-la-democratie-en-amerique-tome-1-a71c0e94`

**Règles** :
1. Source du texte : le titre issu des métadonnées s'il est connu au moment de P0, sinon le nom du fichier.
2. **Translittération** des lettres arabes vers des lettres latines analogues, et des lettres françaises accentuées vers leur équivalent ASCII (é → e, ç → c, œ → oe), avec la bibliothèque `anyascii`.
3. Passage en minuscules, remplacement de tout caractère non alphanumérique par un tiret, fusion des tirets multiples.
4. Longueur maximale : 60 caractères avant le suffixe.
5. **Suffixe de hash obligatoire**.
6. Le nom original du fichier est conservé dans les métadonnées.

**Pourquoi le suffixe de hash** : la translittération de l'arabe perd de l'information (voyelles courtes absentes, plusieurs lettres proches). Deux titres différents peuvent donner le même slug, et le hash garantit l'unicité. Il sert aussi à détecter qu'un même fichier a déjà été ingéré.

**Pourquoi un slug stable** : il est fixé une fois pour toutes à P0. Si le titre est corrigé plus tard, le slug ne change pas, sinon tous les chemins et les liens casseraient.

**Alternatives** :
- *UUID seul* : unique mais illisible (`runs/9b2e…/`). On ne s'y retrouve pas en ligne de commande.
- *Translittération savante* (normes ISO 233 ou ALA-LC pour l'arabe) : plus juste, mais produit des caractères diacritiques (ḥ, ʿ) qui ne sont pas de l'ASCII.

### 6.2 L'arborescence

```
runs/
└── al-hurriyya-wa-al-dawla-3f9a2c1b/
    ├── source.pdf
    ├── book.json                      # fiche du livre (pointe vers la version courante)
    ├── v1/
    │   ├── 00_ingest/diagnosis.json
    │   ├── 01_preanalysis/pages.json
    │   ├── 01_preanalysis/thumbs/p0001.webp …
    │   ├── 02_cover/cover.webp
    │   ├── 03_metadata/explicit.json
    │   ├── 04_toc/draft.json
    │   ├── 04_toc/pages/p0007.png …   # captures des pages de TDM
    │   ├── 05_extract/docling.json
    │   ├── 05_extract/pages.jsonl     # texte et confiance OCR par page
    │   ├── 06_toc/verified.json
    │   ├── 07_structure/tree.json
    │   ├── 08_summary_plan/plan.json
    │   ├── 09_summaries/summaries.json
    │   ├── 10_thematic/implicit.json
    │   ├── 11_translations/{eng,fra}.json
    │   ├── 12_chunks/chunks.jsonl
    │   ├── 13_export/book.json, book.md, book.tei.xml
    │   └── usage.jsonl                # registre des appels aux modèles
    └── v2/ …
```

Le préfixe numérique (`00_`, `01_`…) reflète l'ordre d'exécution : la lecture d'un dossier suffit à comprendre le pipeline.

---

## 7. Le pipeline, étape par étape

### 7.0 Vue d'ensemble

```
PDF
 │
 ▼
[P0 Ingestion et nommage] → slug, hash, diagnostic (natif / scanné, signets, langue)
 │
 ▼
[P1 Pré-analyse des pages liminaires] → classement des n premières et m dernières pages
 │
 ├──▶ [P2 Couverture]
 ├──▶ [P3 Métadonnées explicites] → extraction + enrichissement OpenLibrary
 └──▶ [P4 TDM, tour 1 : brouillon] → signets / visuel / textuel
 │
 ▼
[P5 Extraction du contenu] → Docling + Tesseract, repli DeepSeek-OCR
 │
 ▼
[P6 TDM, tour 2 : vérification] → fuzzy, décalage, numérotations ─▶ (correction humaine)
 │
 ▼
[P7 Structure] → arbre aligné sur le contenu
 │
 ▼
[P8 Plan de résumés] → le LLM choisit les unités à résumer
 │
 ▼
[P9 Résumés map-reduce] → dans la langue du livre
 │
 ▼
[P10 Métadonnées implicites] → thèmes, sujets, entités, lieux
 │
 ▼
[P11 Traduction] → titres, TDM, résumés (pour l'index)
 │
 ▼
[P12 Chunking] → hybride, 512 / 64, titres injectés
 │
 ▼
[P13 Export] → JSON, JSONL, Markdown, TEI + événements

Transversal : [T1 Registre de consommation]  [T2 Planification aux heures creuses]
```

**Correspondance avec le noyau initial** :

| Noyau initial | v1.0 |
|---------------|------|
| F1 Extraction de couverture | P1 + P2 |
| F2 Extraction de metadata | P3 |
| F3 Génération de metadata | P10 |
| F4 Lecture de la table des matières | P4 + P6 |
| F5 Extraction du contenu | P5 |
| F6 Segmentation | P7 |
| F7 Formation des modules résumables | P8 |
| F8 Génération des résumés | P9 |
| F9 Chunking | P12 |
| F9 bis Export | P13 |
| F10 Dashboard | §9 |
| — (nouveau) | P0, P11, T1, T2 |

**Règles communes à toutes les étapes** :
- lecture des entrées et écriture de la sortie dans `runs/{slug}/v{n}/{nn_étape}/` ;
- statut dans le `StateStore` : `pending`, `scheduled`, `running`, `review`, `done`, `failed`, `skipped` ;
- **idempotence** : même entrée et même configuration donnent le même résultat. Pour les étapes LLM, la température est fixée et le prompt est versionné (`prompts/{étape}.v{n}.md`) ;
- chaque appel à un modèle passe par le `UsageLedger` (T1).

---

### P0 — Ingestion et nommage

**Objectif** : identifier le fichier et savoir à quoi on a affaire.

**Traitements** :
- calcul du hash SHA-256 et détection des doublons ;
- génération du **slug** (§6) ;
- diagnostic : nombre de pages, couche texte présente ou non page par page (natif ou scanné), signets (outline), métadonnées XMP, chiffrement, langue probable.

**Outils** : `pypdfium2` (lecture et rendu rapides), `lingua` (détection de langue), `anyascii` (translittération).

**Sortie** : `00_ingest/diagnosis.json`.

---

### P1 — Pré-analyse des pages liminaires

**Objectif** : repérer les pages « spéciales » avant tout traitement lourd, pour les traiter de façon ciblée.

**Pages analysées** :
- les **n premières pages**, avec n dynamique :
  - **n = 15** pour un livre de 300 pages ou moins ;
  - **n = 23** (15 × 1,5, arrondi) au-delà de 300 pages ;
- les **m dernières pages** (m = 8 par défaut), parce que beaucoup de livres français placent la table des matières **à la fin**.

**Classes attribuées à chaque page** (une page peut en avoir plusieurs) :

| Classe | Exemple |
|--------|---------|
| `cover` | Couverture, première de couverture |
| `blank` | Page blanche ou sans contenu textuel |
| `title` | Page de titre, faux-titre |
| `metadata` | Page de copyright, ISBN, éditeur, dépôt légal, crédits |
| `toc` | Table des matières, sommaire |
| `front_matter` | Préface, avant-propos, dédicace, épigraphe |
| `body` | Début du texte courant |
| `back_matter` | Index, bibliographie, quatrième de couverture |

**Méthode** :
1. Pour chaque page, on prépare une **description compacte** : texte de la couche texte (tronqué), nombre de mots, présence d'une image pleine page, densité de numéros en fin de ligne (indice de TDM), mots-clés (« ISBN », « Table des matières », « الفهرس », « المحتويات »…).
2. Un **LLM léger** (DeepSeek Flash) classe les pages à partir de ces descriptions, en un seul appel.
3. **Pages scannées sans couche texte** : on fait un OCR rapide en basse résolution (Tesseract) pour produire la description. Si sa confiance est trop basse, la page est classée par le **modèle de vision** à partir d'une vignette.

**Pourquoi un LLM léger** : la tâche est simple (classer une quinzaine de pages), mais les mises en page sont trop variées pour des règles fixes. Un modèle léger est rapide et ne coûte presque rien.

**Pourquoi des descriptions plutôt que des images** : un modèle texte coûte beaucoup moins qu'un modèle de vision. La vision est réservée aux pages scannées où le texte ne suffit pas.

**Alternatives** : des règles heuristiques seules (gratuites mais fragiles), ou un modèle de vision sur toutes les pages (plus robuste, mais plus cher et plus lent).

**Sortie** : `01_preanalysis/pages.json` (classes, confiance, justification courte) et des vignettes.

---

### P2 — Couverture

**Comportement par défaut** : la première page classée `cover` par P1, sinon la page 1. Rendu en WebP en deux tailles (vignette et grand format).

**Cas difficiles** : couverture décalée (page de garde avant la couverture) ou **page double** (deux pages physiques scannées sur une seule page du PDF). Ces cas sont rares : **aucun traitement automatique** au premier passage. L'interface propose des rectifications :

- choisir une autre page (avec une galerie des vignettes de P1) ;
- **couper une page double** et garder la moitié gauche ou droite ;
- recadrer une zone ;
- téléverser une image ;
- récupérer la couverture via l'ISBN (OpenLibrary Covers).

En mode Batch, l'utilisateur peut **demander une rectification**, qui rejoint une file traitée plus tard.

**Pourquoi ne pas détecter automatiquement les pages doubles** : c'est faisable (rapport largeur/hauteur, ligne de reliure au centre), mais le cas est rare. La rectification manuelle suffit et évite de la complexité. Une détection automatique pourra être ajoutée en V2 si elle s'avère utile.

---

### P3 — Métadonnées explicites

Les **métadonnées explicites** sont celles qui sont **écrites dans le livre** ou dans des bases bibliographiques : titre, sous-titre, auteurs, traducteurs, éditeur, lieu et année d'édition, ISBN, collection, langue, nombre de pages.

**Sources, par ordre de fiabilité** :
1. pages classées `title` et `metadata` par P1 : extraction par le LLM léger dans un schéma strict ;
2. ISBN détecté par expression régulière, avec **vérification de la clé de contrôle** ;
3. métadonnées internes du PDF (XMP), traitées comme de simples indices, car souvent fausses (« Microsoft Word - document1 ») ;
4. **enrichissement OpenLibrary** à partir de l'ISBN, ou à défaut du titre et de l'auteur. Google Books en option.

**Provenance et confiance** : chaque champ garde son origine.

```json
{
  "title": {
    "value": "De la démocratie en Amérique",
    "source": "page:3",
    "confirmed_by": ["openlibrary"],
    "confidence": 0.97
  }
}
```

**Règle** : une correction manuelle (`source: manual`) n'est jamais écrasée par une relance.

**Pourquoi OpenLibrary** : gratuit, ouvert, sans clé d'API, bonne couverture des livres français et anglais. Il fournit aussi des couvertures. Sa couverture des livres arabes est plus faible, d'où l'extraction depuis les pages du livre en priorité.

**Pourquoi extraire avant d'enrichir** : un LLM ou une base externe peuvent se tromper d'édition. Ce qui est écrit dans le livre lui-même fait foi pour cette édition.

---

### P4 — Table des matières, tour 1 : le brouillon

**Objectif** : obtenir une première version de la structure du livre, avant l'extraction complète.

**Stratégie en cascade** :

1. **Signets du PDF** (outline) : s'ils existent et sont cohérents, ils donnent la hiérarchie et les pages PDF. C'est la source la plus fiable.
2. **Méthode visuelle** : obligatoire pour un livre **en arabe sans signets**, et utilisée en repli pour toutes les langues quand la méthode textuelle obtient un mauvais score.
   - Capture en image des pages classées `toc` par P1.
   - Prompt au **modèle de vision** : reproduire la TDM sous forme structurée (titre, niveau, numéro de page tel qu'il est imprimé).
3. **Méthode textuelle** : texte des pages `toc` (couche texte ou OCR) envoyé au LLM avec le même schéma de sortie.

**Format de sortie** de chaque entrée :

```json
{
  "title": "الفصل الثالث: الدولة والمجتمع",
  "level": 2,
  "declared_page": "٤٥",
  "declared_page_system": "arabic_indic",
  "declared_page_value": 45,
  "source": "visual"
}
```

**Score de qualité** du brouillon : monotonie des numéros de page, cohérence des niveaux, proportion du livre couverte, nombre d'entrées plausible.

**Pourquoi la méthode visuelle pour l'arabe** : l'OCR de l'arabe par Tesseract est peu fiable, et une TDM ajoute des difficultés (points de conduite, numéros alignés, deux colonnes). Un modèle de vision lit la page « comme un humain » et restitue directement la structure. Le coût reste faible, puisqu'une TDM fait rarement plus de quelques pages.

**Pourquoi un brouillon** : à ce stade, on n'a pas encore le contenu du livre. On ne peut pas vérifier que les titres et les pages correspondent. C'est le rôle du tour 2.

---

### P5 — Extraction du contenu

**Choix** : **Docling** avec **Tesseract** comme moteur d'OCR, et **DeepSeek-OCR** comme moteur de repli.

**Ce que fait Docling** : il convertit le PDF en document structuré. Il analyse la mise en page avec des modèles de vision locaux, reconnaît titres, paragraphes, listes, tableaux, figures, légendes et notes, reconstitue l'ordre de lecture et lance l'OCR seulement sur les zones en image.

**Ce qu'on extrait** : texte, titres avec leur niveau, tableaux, figures et légendes, notes de bas de page, bibliographie. Chaque bloc garde ses **coordonnées** (page et boîte englobante).

**Nettoyage** : retrait des en-têtes, pieds de page et numéros de page (blocs répétés), recollage des mots coupés en fin de ligne, normalisation Unicode (NFC), normalisation propre à l'arabe pour les comparaisons (§13). **Les numéros de page imprimés sont retirés du texte mais conservés à part** : ils servent au tour 2 de la TDM.

**OCR** :
- mode `auto` par défaut (OCR seulement là où il n'y a pas de texte), modes `force` et `off` ;
- Tesseract avec les langues `fra`, `eng`, `ara` ;
- **score de confiance par page**. En dessous du seuil, la page est **repassée par DeepSeek-OCR**. On peut aussi forcer DeepSeek-OCR sur des pages choisies, ou sur tout le document (par exemple un livre arabe ancien).

**Pourquoi Docling + Tesseract en premier** : gratuit, local, déterministe (même image, même résultat, donc tests reproductibles), et la structure produite par Docling est riche.

**Pourquoi DeepSeek-OCR en repli** : il est conçu pour les documents complexes, gère mieux les mises en page difficiles, et il est accessible comme API gérée sur Vertex AI. C'est cohérent avec le principe « DeepSeek partout où c'est possible ».

**Limites** :
- DeepSeek-OCR sur Vertex AI n'est disponible qu'en **us-central1**.
- Un modèle de vision peut « inventer » du texte plausible là où l'image est illisible. Les pages repassées par le repli sont marquées comme telles.
- Docling sur CPU est lent et gourmand en mémoire sur les gros PDF : traitement par tranches de pages.

**Alternatives** :

| Option | Avantages | Inconvénients |
|--------|-----------|---------------|
| **Docling + Tesseract, repli DeepSeek-OCR (choix)** | Gratuit par défaut, déterministe, repli puissant | Tesseract faible en arabe, repli payant |
| DeepSeek-OCR sur tout le livre | Qualité homogène | Coût et temps, non déterministe |
| Gemini en repli | Très bon sur l'arabe et les mises en page | Moins cohérent avec « DeepSeek partout » (reste en option) |
| Google Document AI | OCR géré et robuste | Payant à la page |
| Marker, Unstructured | Rapides | Structure moins riche (Marker est à inclure dans le benchmark) |

**Sortie** : `05_extract/docling.json` et `05_extract/pages.jsonl` (texte, confiance, moteur utilisé, numéro de page imprimé détecté).

---

### P6 — Table des matières, tour 2 : la vérification

**Objectif** : vérifier que la TDM déclarée correspond au livre réel, et corriger les décalages.

**Trois vérifications** :

**1. Les titres existent-ils dans le contenu ?**
Pour chaque entrée du brouillon, on cherche le titre dans les titres détectés par Docling, puis dans le texte, par **recherche approximative** (bibliothèque `rapidfuzz`, sur du texte normalisé). La recherche se fait d'abord autour de la page attendue, puis s'élargit. On obtient un score de correspondance et la page réelle où le titre apparaît.

**2. Le décalage de pagination**
La page « 45 » imprimée n'est pas la page 45 du PDF (pages liminaires, planches hors texte). On calcule le **décalage** `page_pdf - page_déclarée` pour chaque entrée retrouvée :
- s'il est constant, on l'applique à toutes les entrées ;
- s'il change à un endroit (par exemple après un cahier de photos), on détecte la **rupture** et on applique un décalage par segment ;
- les numéros imprimés relevés en P5 en haut ou en bas des pages servent de contrôle indépendant.

**3. Les systèmes de numérotation**
Les numéros déclarés et imprimés peuvent être :
- en **chiffres arabes** (1, 2, 3) ;
- en **chiffres romains** (i, ii, xiv), en général pour les pages liminaires ;
- en **chiffres indiens**, dits aussi arabes orientaux (١، ٢، ٣ ou ٤٥), dans les livres en arabe ;
- en chiffres persans (۴۵), plus rarement.

Chaque numéro est converti en valeur entière avec son système d'origine. Un livre peut mélanger plusieurs systèmes : romains pour l'introduction, arabes ou indiens pour le corps.

**Résultat** : chaque entrée reçoit un statut.

| Statut | Signification |
|--------|---------------|
| `verified` | Titre retrouvé à la page attendue (après décalage) |
| `shifted` | Titre retrouvé, mais à une autre page : la page est corrigée |
| `fuzzy` | Correspondance partielle : à vérifier |
| `missing` | Titre introuvable : à vérifier |

**Correction humaine** : l'écran de TDM (§9) affiche **les images des pages de TDM** à côté de la saisie du LLM, avec les écarts surlignés. L'utilisateur corrige à l'œil (titres, niveaux, numéros). Avec l'option « pause après la TDM », le pipeline attend cette validation.

**Pourquoi deux tours** : le brouillon est fait sans connaître le contenu. La vérification croise trois sources indépendantes (la TDM, les titres du contenu, les numéros imprimés). C'est cette redondance qui permet de détecter les erreurs.

**Alternative** : faire confiance au LLM en un seul tour. Plus simple, mais un décalage de deux pages fausse silencieusement toute la segmentation.

**Sortie** : `06_toc/verified.json`, avec les décalages et les scores.

---

### P7 — Structure du livre

**Objectif** : construire l'**arbre** du livre à partir de la TDM vérifiée.

**Méthode** : chaque entrée de la TDM devient un nœud. Son contenu va de son titre (position retrouvée en P6) jusqu'au titre suivant de même niveau ou de niveau supérieur.

**Hiérarchie de profondeur variable** : certains livres n'ont que des chapitres, d'autres parties, chapitres, sections et sous-sections. L'arbre n'impose pas de niveaux fixes.

**Nœuds typés** : `preface`, `introduction`, `part`, `chapter`, `section`, `conclusion`, `appendix`, `bibliography`, `index`, `notes`. La bibliographie et l'index sont exclus des résumés.

**Comptage des tokens** : chaque nœud reçoit son nombre de tokens (propre et cumulé avec ses enfants), calculé de façon déterministe. Ce comptage alimente le plan de résumés (P8).

**Identifiants stables** : `{slug}/p01/c03/s02`. Ils survivent à une ré-ingestion tant que la structure ne change pas.

---

### P8 — Plan de résumés

**Le problème** : quelles unités résumer ? Cela dépend de la structure du livre. Des chapitres de taille raisonnable se résument tels quels. Des chapitres très courts gagnent à être regroupés. Un livre fait uniquement de petites sections demande de construire des blocs.

**Choix** : un **planificateur LLM** analyse la TDM en profondeur et décide de la stratégie. Le calcul fournit les faits, des garde-fous encadrent la décision, l'humain peut corriger.

**Entrées du planificateur** :
- l'arbre (P7) avec le **nombre de tokens de chaque nœud** ;
- pour chaque nœud, son titre et un court extrait de début (environ 100 mots) ;
- les seuils de configuration (`min_tokens`, `max_tokens`).

**Les stratégies possibles** :

| Situation dans la TDM | Stratégie |
|-----------------------|-----------|
| Hiérarchie classique (parties, chapitres, sections) et chapitres de taille raisonnable | **Résumer les chapitres**, puis les parties, puis le livre |
| Chapitres trop petits | **Les regrouper** dans les parties existantes, ou dans des **parties synthétiques** s'il n'y en a pas, et résumer ces regroupements |
| Seulement des sections, trop petites | **Les regrouper en blocs cohérents**, décidés par le LLM d'après leurs titres et leurs extraits |
| Chapitre trop long | **Le découper** aux frontières de ses sections, ou de paragraphes si nécessaire |

**Le regroupement « sémantique » se fait par LLM, sans embeddings** : le LLM lit les titres et les extraits des sections consécutives et propose des regroupements thématiquement cohérents, en expliquant chaque choix. Cela respecte la règle « pas d'embeddings dans le projet ».

**Garde-fous** (vérifiés par le code après la réponse du LLM) :
- un bloc ne mélange jamais des sections non consécutives ;
- un bloc ne traverse jamais une frontière de partie ;
- la taille de chaque unité reste entre `min_tokens` et `max_tokens`, sinon elle est ajustée et signalée ;
- tous les nœuds à résumer sont couverts, une fois et une seule.

**Sortie** (`08_summary_plan/plan.json`) :

```json
{
  "strategy": "aggregate_small_chapters",
  "rationale": "18 chapitres de 900 à 2 500 tokens, regroupés en 5 parties synthétiques selon leur thème.",
  "units": [
    {
      "id": "u01",
      "kind": "synthetic_part",
      "title": "Les fondements de l'État moderne",
      "nodes": ["c01", "c02", "c03"],
      "tokens": 6400,
      "rationale": "Trois chapitres sur les origines de l'État."
    }
  ],
  "levels": ["unit", "book"]
}
```

Le plan est **modifiable dans l'interface** (fusionner, scinder, renommer une unité) avant la génération des résumés.

**Pourquoi un LLM plutôt que des seuils fixes** : des seuils fixes ignorent la logique du livre. Ils peuvent fusionner deux chapitres sans rapport, ou couper un raisonnement en deux. Le LLM comprend la TDM, et le comptage de tokens l'empêche de faire des choix irréalistes.

**Alternatives** :
- *Seuils fixes seuls* (la v0.1) : déterministes mais aveugles au sens.
- *Regroupement par embeddings* : exclu par le projet.

---

### P9 — Résumés (map-reduce)

**Principe** :

```
  Unité 1    Unité 2    Unité 3    Unité 4    Unité 5
     │          │          │          │          │
   [MAP]      [MAP]      [MAP]      [MAP]      [MAP]     ← résumer chaque unité du plan
     │          │          │          │          │
     └────┬─────┴────┬─────┘          └────┬─────┘
          ▼          ▼                     ▼
     [REDUCE : partie 1]            [REDUCE : partie 2]    ← si le plan comporte des parties
          └───────────────┬────────────────┘
                          ▼
              [REDUCE : résumé général du livre]
```

- **Map** : chaque unité du plan est résumée indépendamment, en parallèle.
- **Reduce** : les résumés sont combinés en suivant la hiérarchie du plan, jusqu'au **résumé général** du livre.

**Règle de langue** : **les résumés sont rédigés dans la langue d'origine du livre**. Un livre en français a des résumés en français, un livre en arabe des résumés en arabe. Pour un livre en plusieurs langues, on prend la langue dominante. Les traductions sont produites à part, en P11.

**Modèle** : le modèle « puissant » de DeepSeek (par exemple V4 Pro).

**Prompts** : versionnés dans le dépôt. La version du prompt est enregistrée avec chaque résumé.

**Optimisation des coûts** : les appels « map » d'un même livre partagent un long préfixe commun (consignes, métadonnées, TDM). On place ce préfixe **en tête du prompt** pour profiter du cache de contexte de DeepSeek, nettement moins cher en lecture.

**Pourquoi le map-reduce** : il passe à l'échelle de n'importe quelle longueur, il est parallélisable et il suit la structure du livre.

**Alternatives** : tout le livre dans un seul prompt (cher, qualité dégradée sur les longs contextes, pas de résumés intermédiaires) ; résumé itératif de type « refine » (séquentiel et lent) ; résumé extractif (fidèle mais peu lisible, gardé comme base de comparaison pour l'évaluation).

---

### P10 — Métadonnées implicites et thématiques

Les **métadonnées implicites** ne sont pas écrites dans le livre : elles sont **déduites** de son contenu.

**Sources** :
- la **TDM vérifiée** (P6), qui donne le plan et les sujets abordés ;
- le **résumé général** (P9), dont on extrait les entités nommées.

**Champs produits** :

| Champ | Exemple |
|-------|---------|
| Thèmes | démocratie, État, société civile |
| Sujets | révolution syrienne, philosophie politique |
| Discipline | science politique, histoire |
| Entités nommées : personnes | Alexis de Tocqueville, Hannah Arendt |
| Entités nommées : organisations | Nations unies |
| Zones géographiques | Syrie, Damas, Europe |
| Période couverte | XIXe siècle, 2011-2020 |
| Mots-clés | 5 à 10 |

Pour chaque entité nommée, on enregistre sa **forme dans la langue d'origine** (par exemple « Alexis de Tocqueville » en caractères latins, même dans un livre arabe qui écrit « ألكسيس دو توكفيل »). Cette information est réutilisée par la traduction (P11).

**Provenance** : chaque valeur est marquée `generated`, avec le modèle et la version du prompt.

**Pourquoi après les résumés** : le résumé général condense tout le livre. Il est bien plus riche que les premières pages, et bien moins cher à analyser que le texte intégral.

---

### P11 — Traduction pour l'index

**Objectif** : rendre chaque livre **interrogeable dans plusieurs langues** par le futur index, sans traduire le texte intégral.

**Ce qui est traduit** :
- le titre, et les titres de la TDM ;
- les résumés de toutes les unités et le résumé général ;
- les métadonnées thématiques (thèmes, sujets).

**Ce qui n'est pas traduit** : le texte intégral du livre.

**Langues cibles** : par défaut, **les autres langues parmi français, anglais et arabe**. Un livre arabe est traduit en français et en anglais, un livre français en anglais et en arabe.

> **À valider** : ce triangle français, anglais, arabe convient-il comme valeur par défaut ?

**Usage** : ces traductions **nourrissent l'index**. Elles ne sont pas destinées à être lues dans l'interface, même si l'écran du livre permet de les consulter pour vérification.

**Traduction à la demande** : depuis l'interface, on peut lancer ou relancer la traduction **des résumés d'un chapitre donné**, avec un profil de traduction choisi.

**Profils de traduction** (configurables par l'utilisateur, avec des profils partagés gérés par l'Admin) :
- **consignes** : registre, style, public visé, conventions (par exemple « garder les termes techniques arabes translittérés entre parenthèses ») ;
- **glossaire spécialisé** : correspondances imposées entre termes (`المجتمع المدني` → « société civile », `civil society`) ;
- **modèle** utilisé.

**Règle des entités nommées** : à la **première occurrence** d'une personne, d'un lieu ou d'une organisation dans un texte traduit, on ajoute sa **forme dans sa langue d'origine** entre parenthèses. Exemple dans un résumé traduit en arabe : « ألكسيس دو توكفيل (Alexis de Tocqueville) ». Les occurrences suivantes utilisent la seule forme traduite. Cette règle s'appuie sur les entités extraites en P10.

**Contrôle** : après traduction, le code vérifie que les termes du glossaire sont bien respectés et que les entités de P10 apparaissent avec leur forme d'origine à leur première occurrence. Les écarts sont signalés.

**Pourquoi traduire les résumés plutôt que le texte** : c'est beaucoup moins cher, cela suffit pour retrouver un livre ou un chapitre à partir d'une requête dans une autre langue, et cela évite de produire une traduction intégrale d'un livre sous droits.

---

### P12 — Chunking

**Choix** : **une seule stratégie, hybride et guidée par la structure**.

- Les chunks sont produits **à l'intérieur des nœuds de la structure** (P7) : un chunk ne traverse jamais une frontière de section.
- À l'intérieur d'une section, découpage en chunks de **512 tokens au maximum**, avec un **recouvrement de 64 tokens**, en coupant de préférence aux frontières de paragraphes puis de phrases.
- **Injection des titres** : chaque chunk est précédé du chemin de titres de sa section (« Partie I > Chapitre 3 : La société civile > 3.2 Les associations »). Le texte brut et le texte avec titres sont conservés séparément.
- Base technique : le `HybridChunker` de Docling, qui respecte déjà la structure et ne coupe pas les tableaux.

**Ce que porte chaque chunk** : identifiant stable, chemin hiérarchique, identifiant du nœud et de l'unité de résumé, pages de début et de fin, positions de caractères, langue, nombre de tokens, hash du texte (pour détecter les changements lors d'une ré-ingestion).

**Pourquoi cette stratégie suffit** : l'index de la plateforme pourra appliquer ensuite des méthodes de recherche fine, comme un **cross-encoder** en re-classement ou **ColBERT** (interaction tardive au niveau des tokens). Ces méthodes fonctionnent bien avec des chunks propres, de taille régulière, contextualisés par leurs titres. Multiplier les stratégies de chunking compliquerait le contrat de données sans bénéfice clair pour la V1.

**Alternatives** : taille fixe sans structure (coupe les idées), chunking sémantique (demande des embeddings, exclus), un chunk par section (tailles trop inégales).

---

### P13 — Export

**Formats** :
- **JSON** : le document complet (métadonnées explicites et implicites, TDM, arbre, plan, résumés, traductions).
- **JSONL** : un chunk par ligne, format standard pour un indexeur.
- **Markdown** : le livre structuré et ses résumés, lisible par un humain.
- **XML TEI** : le standard des humanités numériques pour l'encodage de textes.

**Structure de l'export TEI** :

```xml
<TEI xmlns="http://www.tei-c.org/ns/1.0" xml:lang="fr">
  <teiHeader>
    <fileDesc>
      <titleStmt>
        <title>De la démocratie en Amérique</title>
        <author>Alexis de Tocqueville</author>
      </titleStmt>
      <publicationStmt><p>Produit par Delonghi, 2026-11-26</p></publicationStmt>
      <sourceDesc>
        <biblStruct>…éditeur, année, ISBN…</biblStruct>
      </sourceDesc>
    </fileDesc>
    <profileDesc>
      <langUsage><language ident="fr"/></langUsage>
      <textClass><keywords>…thèmes et sujets…</keywords></textClass>
    </profileDesc>
  </teiHeader>
  <text>
    <front>…préface…</front>
    <body>
      <div type="part" n="1">
        <head>Première partie</head>
        <div type="chapter" n="1" xml:id="c01">
          <head>Chapitre premier</head>
          <pb n="15" facs="#pdf-p23"/>
          <p>…</p>
          <note place="foot">…</note>
        </div>
      </div>
    </body>
    <back>…bibliographie, index…</back>
  </text>
</TEI>
```

- les `div` imbriquées reproduisent l'arbre (P7) ;
- `<pb>` marque chaque saut de page, avec le numéro imprimé (`n`) et la page PDF (`facs`) ;
- `<note>` encode les notes de bas de page ;
- `xml:lang` indique la langue ;
- les résumés sont placés dans des éléments séparés (`<div type="summary">`) et étiquetés comme générés.

**Pourquoi TEI** : c'est le format de référence des bibliothèques numériques et de la recherche en humanités. Il rend les données de Delonghi exploitables par des outils existants et signale une compétence rare pour un profil data et IA.

**Événements** : publication de `book.ingested` puis `book.updated` sur Pub/Sub.

---

### T1 — Registre de consommation (transversal)

**Objectif** : pour chaque livre, savoir **combien de tokens ont été consommés, avec quel modèle, à quelle étape, et à quel coût**.

**Chaque appel à un modèle** est enregistré par le `UsageLedger` :

```json
{
  "book": "al-hurriyya-wa-al-dawla-3f9a2c1b",
  "version": "v1",
  "step": "P9_summarize",
  "unit": "u03",
  "provider": "deepseek",
  "model": "deepseek-v4-pro",
  "input_tokens": 6120,
  "cached_input_tokens": 1800,
  "output_tokens": 640,
  "pages": null,
  "pricing_window": "off_peak",
  "unit_prices": { "input": 0.0, "cached_input": 0.0, "output": 0.0 },
  "cost_usd": 0.0019,
  "latency_ms": 8400,
  "prompt_version": "summarize_map.v2",
  "timestamp": "2026-11-26T18:04:11Z"
}
```

Pour DeepSeek-OCR, le coût peut être calculé à la page (`pages`).

**Grille tarifaire** : un fichier `pricing.yaml`, versionné et daté, contient les prix par modèle et par fenêtre tarifaire. Le coût est calculé **au moment de l'appel** avec la grille en vigueur. Les prix réels sont rapprochés de la facture en fin de mois.

**Agrégations** : par livre, par étape, par modèle, par utilisateur, par mois. Elles sont affichées sur la fiche du livre, avec `delonghi usage`, et dans le tableau de bord. Le registre sert aussi à appliquer les **quotas de coût**.

**Pourquoi** : c'est indispensable pour tenir un budget de 20 €/mois, pour comparer les fournisseurs et pour la vitrine. Montrer « ce livre de 312 pages a coûté 0,21 $ » est très parlant.

---

### T2 — Planification aux heures creuses (transversal)

**Contexte** : l'API directe de DeepSeek applique des tarifs **heures pleines / heures creuses**. Au moment de la rédaction, les heures pleines sont de 9 h à 12 h et de 14 h à 18 h (heure de Pékin) en semaine, le week-end est entièrement en heures creuses, et le tarif plein vaut environ le double du tarif creux. Ces règles ont changé plusieurs fois : elles sont donc **configurables** et datées.

**Conversion pour Paris** (UTC+8 pour Pékin) :
- en hiver (UTC+1) : heures pleines de **2 h à 5 h** et de **7 h à 11 h** ;
- en été (UTC+2) : heures pleines de **3 h à 6 h** et de **8 h à 12 h**.

**Fonctionnement en mode Batch** :
1. Les étapes **sans LLM coûteux** (P0, P5, P7, P12, P13) s'exécutent immédiatement.
2. Les étapes **LLM** (P1, P3, P4, P6 en cas de besoin, P8, P9, P10, P11) passent au statut `scheduled` si l'on est en heures pleines.
3. **Cloud Scheduler** déclenche, au début de chaque fenêtre creuse, un job qui reprend les étapes planifiées.
4. Si une fenêtre creuse se termine pendant un traitement, les appels en cours se terminent et les suivants attendent la fenêtre suivante (option configurable).
5. Option **« urgent »** pour tout exécuter immédiatement.

**En mode One Shot**, l'exécution est immédiate par défaut : l'utilisateur attend le résultat.

**Pourquoi c'est simple à mettre en place** : comme chaque étape est indépendante et ses artefacts conservés (principes 2 et 3), suspendre puis reprendre une ingestion ne demande aucun mécanisme particulier.

**Alternative** : l'API batch asynchrone d'un fournisseur, quand elle existe. C'est aussi moins cher, mais propre à chaque fournisseur. La planification par fenêtres reste générique.

---

## 8. Le contrat de données

### 8.1 Trois règles

1. **Schéma versionné** : chaque sortie déclare `schema_version`.
2. **Schéma publié** : les modèles Pydantic génèrent un JSON Schema publié dans `schemas/v1/`.
3. **Identifiants stables** : slug du livre, identifiants des nœuds, des unités de résumé et des chunks.

### 8.2 Entités principales

```
Book
 ├── slug, sha256, original_filename, schema_version, current_version
 ├── rights_level : public_domain | licensed | copyrighted
 ├── languages, main_language
 ├── cover (URIs, rectification appliquée)
 ├── metadata_explicit  (champs avec provenance et confiance)
 ├── metadata_implicit  (thèmes, sujets, entités avec forme d'origine, lieux, période)
 ├── toc : TocEntry[]   (titre, niveau, page déclarée, système de numérotation,
 │                       page PDF, statut de vérification, score)
 ├── page_offsets       (décalages par segment)
 ├── structure : Node[] (id, kind, title, level, pages, tokens, children)
 ├── summary_plan       (stratégie, justification, unités)
 ├── summaries : Summary[]       (id, unit_id, level, language, text, model, prompt_version)
 ├── translations : Translation[] (target_id, source_lang, target_lang, text, profile_id, model)
 ├── chunks : Chunk[]            (id, node_path, unit_id, pages, offsets, tokens,
 │                                text_hash, text, text_with_titles, language)
 └── usage_summary               (totaux par étape et par modèle)

IngestionJob
 ├── id, slug, user_id, mode (oneshot | batch), batch_id
 ├── config (snapshot), llm_schedule (now | off_peak)
 └── steps[] : {name, status, scheduled_for, started_at, ended_at, artifact_uri, error}

UsageRecord     (voir T1)
TranslationProfile (id, owner, instructions, glossary[], model, shared)
User            (id, email, role, quotas, consommation du mois)
IngestionRequest (id, user_id, fichier, config, rights_declaration, status, admin_comment)
```

### 8.3 Où vivent les données

| Où | Quoi |
|----|------|
| **Cloud Storage** | PDF sources, sortie Docling complète, vignettes et captures de pages, artefacts de chaque étape, exports |
| **Firestore** | Utilisateurs, demandes, jobs et statuts, fiche du livre, métadonnées, TDM, arbre, plan, résumés, traductions, profils de traduction, registre de consommation, et pointeurs vers les fichiers |

**Pourquoi pas Cloud Storage seul** : pas de requêtes possibles (« mes livres », « étapes planifiées »), écritures concurrentes risquées, suivi d'état fragile.

**Pourquoi Firestore** : niveau gratuit généreux (1 Gio, 50 000 lectures et 20 000 écritures par jour au moment de la rédaction), pas de coût fixe, intégration native avec Firebase Authentication.

**Limites** : NoSQL (relations modélisées à la main), documents limités à 1 Mio (le volumineux reste dans Cloud Storage), coût à surveiller si le front lit en boucle.

**Alternative : Cloud SQL Postgres**. Relationnel et adapté à la future plateforme, mais avec un coût fixe d'environ 9 à 10 $/mois. Grâce aux adaptateurs, une migration ultérieure ne touche pas au pipeline.

> **Chunks dans Firestore** : un livre produit plusieurs centaines à quelques milliers de chunks. Pour ménager le quota d'écritures, les chunks sont stockés **en JSONL dans Cloud Storage**. Firestore ne garde que leur nombre et un pointeur vers le fichier.

### 8.4 Intégration avec la plateforme

- **Événements Pub/Sub** : `book.ingested`, `book.updated` (avec la liste des éléments modifiés).
- **API de lecture** : `GET /books/{slug}`, `/books/{slug}/chunks`, `/books/{slug}/translations?lang=eng`.

La plateforme n'accède jamais directement à la base de Delonghi.

### 8.5 Ré-ingestion et versions

Une ré-ingestion crée une nouvelle version (`v2`). L'ancienne est conservée. Les identifiants des éléments inchangés (même chemin, même hash) restent les mêmes. L'événement `book.updated` liste les changements.

---

## 9. Front-end

### 9.1 Écrans

1. **Accueil public** : présentation du projet, schéma du pipeline, livres de démo, liens GitHub et CV.
2. **Bibliothèque** : couvertures, filtres (langue, statut, auteur, thème, niveau de droits).
3. **Lecteur structuré** (l'écran vitrine) : PDF à gauche (`pdf.js`), contenu extrait à droite, synchronisés par page. Panneau latéral : TDM, arbre, plan de résumés, résumés, métadonnées, traductions, chunks.
4. **Fiche du livre** : métadonnées explicites et implicites (éditables), couverture, **registre de consommation** (tableau et graphique par étape et par modèle).
5. **Écran de TDM** (correction à l'œil) :
   - à gauche, **les images des pages détectées comme TDM**, avec zoom ;
   - à droite, **la TDM saisie par le LLM**, éditable (titre, niveau, numéro de page déclaré, page PDF) ;
   - surlignage des entrées `shifted`, `fuzzy` et `missing` ;
   - un clic sur une entrée ouvre la page PDF correspondante pour contrôler le titre ;
   - bouton « valider la TDM », qui relance les étapes en aval.
6. **Écran de couverture** : galerie des vignettes, choix d'une autre page, **découpe d'une page double** (gauche ou droite), recadrage, téléversement, récupération par ISBN.
7. **Plan de résumés** : unités proposées par le LLM avec leur justification et leur taille. Fusionner, scinder, renommer, puis valider.
8. **Traduction** : choix d'un chapitre, d'une langue et d'un profil, puis lancement. Écran de gestion des profils (consignes, glossaire).
9. **Nouvelle ingestion** : dépôt, presets (« Rapide et économique », « Qualité maximale », « Livre arabe scanné »), réglages détaillés générés depuis le JSON Schema, choix du mode heures creuses pour un batch.
10. **Suivi des jobs** : progression par étape, statut `planifiée` avec l'heure prévue, logs, relance.
11. **Admin** : demandes, utilisateurs et quotas, configurations, profils partagés, tableau de bord.

### 9.2 Choix techniques

**Choix** : React + TypeScript, **Vite**, **shadcn/ui** (sur Tailwind), **TanStack Query**, `pdf.js` pour le rendu des PDF.

**Pourquoi** : React est imposé et tu le connais. Vite suffit pour une application monopage. shadcn/ui donne une interface soignée et modifiable. TanStack Query gère le cache et le rafraîchissement, utile pour suivre la progression des jobs.

**Alternatives** : Next.js (le rendu serveur demande un serveur Node.js), MUI (plus lourd).

### 9.3 Hébergement et démo statique

**Choix** : **Firebase Hosting** (CDN, niveau gratuit). Les données des livres de démo sont **pré-générées en JSON statiques** : le Viewer n'appelle jamais l'API. La démo s'affiche instantanément, même si l'API est en veille ou si le budget LLM est épuisé.

### 9.4 Sens de lecture

Affichage de droite à gauche automatique (`dir="auto"`) pour le contenu arabe, y compris dans les textes mêlant arabe et français. Polices adaptées (par exemple Noto Naskh Arabic).

---

## 10. Choix technologiques argumentés

| Domaine | Choix | Principales alternatives |
|---------|-------|--------------------------|
| Langage du noyau | Python 3.12 | — |
| Gestion du projet | uv | Poetry, pip-tools |
| Modèles de données | Pydantic v2 | dataclasses, attrs |
| CLI | Typer | argparse, Click |
| API | FastAPI | Flask, Django REST |
| Lecture et rendu PDF | pypdfium2 | PyMuPDF (licence AGPL), pypdf |
| Extraction structurée | Docling | Marker, Unstructured |
| OCR | Tesseract (via Docling) | EasyOCR, RapidOCR |
| OCR de repli et vision | DeepSeek-OCR (Vertex AI) | Gemini (option), Document AI |
| LLM | API directe de DeepSeek | Gemini, Claude (options, via Vertex AI) |
| Client LLM | SDK compatible OpenAI (l'API DeepSeek l'est) | LiteLLM |
| Recherche approximative | rapidfuzz | thefuzz, difflib |
| Translittération | anyascii | Unidecode, python-slugify |
| Détection de langue | lingua | fastText, langdetect |
| Tokenisation | tokenizer du modèle utilisé | tiktoken (approximation) |
| Métadonnées externes | OpenLibrary | Google Books (option) |
| État | Firestore | Cloud SQL Postgres |
| Fichiers | Cloud Storage | — |
| Exécution | Cloud Run (service + jobs) | GKE, VM |
| Planification | Cloud Scheduler | cron sur une VM |
| Événements | Pub/Sub | Eventarc, Cloud Tasks |
| Authentification | Firebase Authentication (Google) | Identity Platform, Auth0 |
| Front | React + TypeScript + Vite + shadcn/ui | Next.js, MUI |
| Hébergement front | Firebase Hosting | Cloud Storage + CDN |
| Observabilité LLM | Langfuse | LangSmith, Phoenix |
| Infra as code | Terraform | Pulumi |
| CI/CD | GitHub Actions | Cloud Build |

**Pourquoi FastAPI** : même logique que Pydantic et Typer, documentation OpenAPI automatique (le client TypeScript du front en est généré), et tu l'as déjà utilisé en production.

**Pourquoi Terraform** : toute l'infrastructure est décrite en code, versionnée et reproductible. C'est une compétence demandée, visible dans le dépôt.

**Pourquoi pypdfium2 plutôt que PyMuPDF** : PyMuPDF est excellent, mais sous licence AGPL, contraignante pour un futur service en ligne. pypdfium2 est sous licence permissive et rend les pages rapidement.

---

## 11. Les fournisseurs d'IA et leurs coûts

### 11.1 Répartition des modèles

| Usage | Modèle par défaut | Accès | Options |
|-------|-------------------|-------|---------|
| Classement des pages (P1), extraction des métadonnées (P3), TDM textuelle (P4), plan de résumés (P8) | **DeepSeek léger** (par exemple V4 Flash) | API directe DeepSeek | Gemini Flash |
| Résumés (P9), métadonnées implicites (P10), traduction (P11) | **DeepSeek puissant** (par exemple V4 Pro) | API directe DeepSeek | Claude, Gemini Pro |
| TDM visuelle (P4), classement des pages scannées (P1), OCR de repli (P5) | **DeepSeek-OCR** | Vertex AI, us-central1 | Gemini (vision) |

Le choix du modèle se fait **par étape** dans la configuration. Toutes les étapes passent par les interfaces `LLMProvider` et `VisionProvider`.

### 11.2 Pourquoi l'API directe de DeepSeek

- **Même code en local et dans le cloud** : une clé d'API suffit.
- **Heures creuses** : la réduction ne s'applique qu'à l'API directe (T2).
- **Cache de contexte** : les préfixes communs (consignes, TDM) sont facturés beaucoup moins cher en lecture, ce qui profite au map-reduce.
- **API compatible OpenAI** : on utilise un client standard, et changer de fournisseur est simple.

**Contreparties** :
- On apprend moins Vertex AI. L'apprentissage de GCP passe par Cloud Run, Firestore, Pub/Sub, Scheduler, Terraform et Vertex AI pour la vision.
- Les textes sont envoyés aux serveurs de DeepSeek. Décision du projet : pas d'enjeu RGPD.
- Les tarifs de DeepSeek ont beaucoup augmenté avec la génération V4. Ils restent à surveiller grâce au registre (T1).

### 11.3 Pourquoi DeepSeek-OCR via Vertex AI

C'est la façon la plus simple d'accéder à DeepSeek-OCR comme API gérée, sans héberger de GPU. La région us-central1 est la seule disponible au moment de la rédaction. C'est accepté pour ce projet.

**Alternative** : héberger le modèle open source DeepSeek-OCR soi-même sur un GPU Cloud Run. Possible, mais plus cher pour un faible volume, et plus complexe.

### 11.4 Ordre de grandeur des coûts LLM par livre

Pour un livre de 300 pages (environ 100 000 à 150 000 tokens de texte) :

| Étape | Volume indicatif |
|-------|------------------|
| P1, P3, P4, P8 (modèle léger) | 20 000 à 40 000 tokens en entrée |
| P9 résumés (modèle puissant) | 150 000 à 250 000 tokens en entrée, 20 000 à 40 000 en sortie |
| P10 métadonnées implicites | 5 000 à 10 000 tokens |
| P11 traduction (2 langues) | 40 000 à 80 000 tokens en entrée et autant en sortie |
| P4 / P5 vision | quelques pages à quelques dizaines de pages |

L'ordre de grandeur est de **quelques dizaines de centimes à environ 1 € par livre**, selon le modèle, la fenêtre tarifaire et le nombre de pages repassées en vision. Les chiffres réels seront mesurés par le registre (T1) et publiés dans le README.

---

## 12. Déploiement GCP et budget

### 12.1 Services et coûts attendus (budget : 20 €/mois)

| Service | Rôle | Coût attendu |
|---------|------|--------------|
| Cloud Run (service) | API | ~0 € (niveau gratuit) |
| Cloud Run (jobs) | Worker | ~0 à 2 € |
| Cloud Scheduler | Heures creuses | ~0 € (quelques tâches gratuites par compte) |
| Cloud Storage | Fichiers | < 1 € |
| Firestore | État | ~0 € (niveau gratuit) |
| Pub/Sub | Événements | ~0 € |
| Firebase Hosting et Authentication | Front, connexion | ~0 € |
| Artifact Registry | Images Docker | < 1 € |
| API DeepSeek | LLM | **Poste principal** |
| Vertex AI (DeepSeek-OCR) | Vision | Faible (pages ciblées) |
| Nom de domaine | Lien du CV | ~1 €/mois |

### 12.2 L'OCR local ne coûte presque rien

Au moment de la rédaction, Cloud Run facture les jobs environ 0,000018 $ par vCPU-seconde et 0,000002 $ par Gio-seconde, avec un niveau gratuit de 240 000 vCPU-secondes et 450 000 Gio-secondes par mois. Avec l'hypothèse (à mesurer) de 3 à 5 secondes par page et par vCPU, et 4 Gio de mémoire, on peut traiter environ **80 à 100 livres scannés de 300 pages par mois dans le niveau gratuit**, puis de l'ordre de 3 à 5 centimes par livre.

### 12.3 Garde-fous budgétaires

- alertes de budget GCP à 50 %, 80 % et 100 % ;
- plafond de dépense mensuel sur le compte DeepSeek (crédit prépayé) ;
- quotas de coût par rôle, appliqués grâce au registre (T1) ;
- validation Admin pour les Testers ;
- heures creuses par défaut pour les batchs ;
- nombre maximal d'instances et de tâches parallèles ;
- démo statique : les visites ne coûtent rien.

### 12.4 Démarrage à froid

- La démo est statique : aucun impact pour le Viewer.
- L'image de l'API (légère) est séparée de celle du worker (lourde : Docling, Tesseract, modèles).
- Les modèles Docling sont intégrés à l'image au moment du build.

### 12.5 Région

`europe-west1` ou `europe-west9` pour Cloud Run, Firestore et Cloud Storage (latence depuis la France). `us-central1` pour DeepSeek-OCR sur Vertex AI.

---

## 13. Multilinguisme et arabe

L'arabe est dans la V1.

| Étape | Enjeu | Réponse |
|-------|-------|---------|
| P0 nommage | Caractères non ASCII | Translittération `anyascii` + suffixe de hash |
| P1 pré-analyse | Pages scannées | OCR rapide, puis vision si la confiance est basse |
| P4 TDM | OCR arabe peu fiable | **Méthode visuelle** obligatoire sans signets |
| P5 extraction | Tesseract faible en arabe | Repli DeepSeek-OCR, éventuellement forcé sur tout le livre |
| P5, P6 normalisation | Variantes d'écriture | Unification des formes de l'alif (أ إ آ → ا), du yā' et de l'alif maqsūra (ى / ي), retrait optionnel des diacritiques et du tatwīl, **pour comparer seulement** |
| P6 numérotation | Chiffres indiens (٠١٢٣) et persans (۰۱۲۳) | Conversion en entiers avec mémoire du système d'origine |
| P9 résumés | Langue d'origine | Résumés en arabe pour un livre arabe |
| P10, P11 entités | Noms étrangers transcrits en arabe | Forme d'origine conservée et ajoutée à la première occurrence dans les traductions |
| Front | Sens de lecture | `dir="auto"`, polices adaptées |

**Règle** : la normalisation sert à **comparer et rechercher**. Le texte **original** est toujours conservé, affiché et exporté.

**Livres de démo** : des œuvres du domaine public en français (Gallica), en anglais (Project Gutenberg) et en arabe (à sélectionner en vérifiant leur statut), pour une démo trilingue.

---

## 14. Droit d'auteur et transparence

> Cette section décrit des choix de conception prudents. Elle ne constitue pas un avis juridique.

### 14.1 Le cadre en quelques mots

En France, la reproduction d'une œuvre protégée demande l'autorisation de l'auteur, sauf exceptions (article L122-5 du Code de la propriété intellectuelle), notamment la **copie privée** et la **courte citation**. Un résumé est généralement admis s'il ne se substitue pas à l'œuvre. Les œuvres du **domaine public** sont librement réutilisables, mais une traduction ou une édition récente peut, elle, être protégée.

### 14.2 Règles de conception

1. **Niveau de droits par document** : `public_domain`, `licensed`, `copyrighted` (par défaut).
2. **Démo publique** : seuls les livres `public_domain` (et `licensed` si la licence le permet) sont visibles par le Viewer.
3. **Texte intégral** : pour un livre `copyrighted`, le texte intégral et les chunks restent dans l'espace privé de leur propriétaire. Leur transmission à la plateforme sera encadrée par les règles de la plateforme.
4. **Pas de traduction du texte intégral** : seuls les titres, la TDM et les résumés sont traduits.
5. **Déclaration au dépôt** : le Tester déclare détenir légalement le document. L'Admin peut refuser une demande pour un motif de droits.
6. **Rétention** : option de suppression des PDF sources après un délai.

### 14.3 Transparence des contenus générés

Les résumés, les métadonnées implicites et les traductions sont **étiquetés comme générés par IA** dans l'interface et dans les exports (`generated_by: {provider, model, prompt_version}`), conformément aux obligations de transparence de l'AI Act. C'est aussi une bonne pratique de traçabilité.

### 14.4 Données personnelles

Décision du projet : **pas d'enjeu RGPD spécifique**. Les seules données personnelles sont l'email et le nom issus de la connexion Google. Une page « Confidentialité » minimale l'indique.

---

## 15. Qualité : tests, évaluation, benchmark

### 15.1 Les tests avant le code (TDD)

Pour chaque module : écrire les tests, les voir échouer, écrire le code minimal, remanier.

**Pourquoi** : avec un développement assisté par Claude Code, les tests sont la **spécification exécutable**. Ils disent à l'agent ce qui est attendu et vérifient qu'il l'a fait.

### 15.2 Trois niveaux de tests

| Niveau | Quoi | Outils |
|--------|------|--------|
| **Unitaires** | Fonctions du noyau avec de faux adaptateurs. Exemples : translittération et slug, conversion des chiffres romains et indiens, calcul du décalage de pagination, garde-fous du plan de résumés, découpage en chunks, calcul des coûts, fenêtres tarifaires | pytest, Hypothesis |
| **Golden** | Pipeline complet sur un **corpus de référence** de 6 à 10 PDF courts : natif français avec signets, natif anglais sans signets, scanné français, **arabe scanné sans signets**, livre avec TDM à la fin, livre avec décalage de pagination et chiffres romains, livre avec couverture en page double. Sorties comparées à des résultats validés à la main | pytest + fichiers attendus versionnés |
| **Intégration** | API + Firestore + Cloud Storage via les émulateurs Firebase, puis un projet GCP de test en CI | pytest, émulateurs |

Les appels aux modèles sont **enregistrés puis rejoués** dans les tests (mode « cassette ») : les tests restent gratuits, rapides et déterministes.

**Couverture visée** : 85 % sur le noyau.

### 15.3 Évaluation

| Élément | Métrique |
|---------|----------|
| Pré-analyse (P1) | Précision du classement des pages sur le corpus |
| TDM (P4 + P6) | Proportion d'entrées correctes (titre, niveau, page PDF) avant et après vérification |
| Plan de résumés (P8) | Respect des garde-fous, jugement humain sur la cohérence des regroupements |
| Résumés (P9) | Fidélité et couverture (LLM juge de type G-Eval et échantillonnage humain), comparaison avec une base extractive |
| Traduction (P11) | Respect du glossaire et de la règle des entités (vérification automatique), qualité (échantillonnage) |

Les résultats sont suivis dans **Langfuse**, par version de prompt et par modèle.

### 15.4 Benchmark OCR

- **Corpus** : environ 20 pages difficiles (scans médiocres, deux colonnes, tableaux, arabe vocalisé et non vocalisé, pages de TDM), transcrites à la main.
- **Moteurs** : Tesseract, DeepSeek-OCR, Gemini, éventuellement Marker.
- **Métriques** : taux d'erreur par caractère (CER) et par mot (WER), temps et coût par page.
- **Livrable** : tableau et graphique dans le README. C'est un contenu à forte valeur pour la vitrine.

### 15.5 CI/CD

- **À chaque push** : ruff, mypy, tests unitaires et golden.
- **À chaque fusion sur `main`** : build des images, déploiement en test, puis en production après validation.
- **Outil** : GitHub Actions, avec badges visibles dans le README.

---

## 16. Observabilité

- **Journaux structurés** (JSON) dans Cloud Logging, avec le slug et l'identifiant du job dans chaque ligne.
- **Traces LLM** dans Langfuse : prompt, réponse, modèle, tokens, coût, latence, version du prompt.
- **Registre de consommation** (T1) : la source de vérité des coûts.
- **Métriques métier** : durée par étape, taux d'erreur, pages traitées, proportion de pages repassées en vision, proportion d'entrées de TDM corrigées.
- **Alertes** : échecs répétés, dépassement du budget.

---

## 17. La vitrine recruteurs

L'un des objectifs du projet est de mettre son lien sur ton CV pour qu'un recruteur le voie et soit convaincu par ton profil.

**Liste de contrôle** :

- [ ] Lien stable sur un nom de domaine propre.
- [ ] Accès immédiat sans compte, démo statique instantanée.
- [ ] Page d'accueil qui explique le projet en 30 secondes.
- [ ] Lecteur côte à côte sur 3 livres de démo (français, anglais, arabe).
- [ ] Écran de TDM montrant la vérification en deux tours (le plus démonstratif sur le plan technique).
- [ ] Registre de consommation visible : « ce livre a coûté X ».
- [ ] Vidéo courte (1 à 2 minutes).
- [ ] Dépôt GitHub public : README soigné, schéma d'architecture, installation, badges CI et couverture.
- [ ] Benchmark OCR et évaluation des résumés chiffrés.
- [ ] Ce document et des fiches de décision (ADR) au fil du projet.

**Ce que le projet démontre** : ingénierie logicielle (architecture hexagonale, TDD, CI/CD), data engineering (pipeline, artefacts versionnés, contrat de données), NLP et GenAI (OCR, TDM, map-reduce, traduction contrôlée, évaluation), cloud (GCP, Terraform, serverless, maîtrise des coûts), humanités numériques (TEI, multilinguisme, arabe), sens produit (rôles, parcours, vitrine).

---

## 18. Roadmap, risques et questions ouvertes

### 18.1 Roadmap indicative (V1 en 1 à 2 mois)

| Phase | Contenu | Résultat |
|-------|---------|----------|
| **0. Fondations** (sem. 1) | Dépôt, uv, ruff, mypy, pytest, CI, corpus de référence, modèles Pydantic, ports, adaptateurs locaux, slug, `delonghi artifacts`, registre de consommation | `delonghi --help` et `delonghi artifacts` fonctionnent |
| **1. Pages liminaires** (sem. 2) | P0, P1, P2, P3 (avec OpenLibrary), P4 (signets, textuel, visuel) | Couverture, métadonnées explicites et brouillon de TDM |
| **2. Contenu et TDM vérifiée** (sem. 3) | P5 (Docling, Tesseract, repli DeepSeek-OCR), P6, P7, début du benchmark OCR | TDM vérifiée et structure fiables sur le corpus |
| **3. Génération** (sem. 4-5) | P8, P9, P10, P11 (profils, glossaires), P12, P13 (dont TEI), Langfuse | Pipeline complet en local |
| **4. Cloud** (sem. 5-6) | Terraform, adaptateurs GCP, API, worker, Pub/Sub, Scheduler et heures creuses, authentification | Pipeline complet sur GCP |
| **5. Front et vitrine** (sem. 6-8) | React : lecteur, écran de TDM, couverture, plan, traduction, ingestion, admin, démo statique, README, vidéo | Lien prêt pour le CV |

### 18.2 V2 et au-delà

- Détection automatique des pages doubles et des couvertures décalées.
- Mode One Shot pas à pas.
- Garde-fou de similarité entre résumés et texte source.
- Export Parquet, EPUB.
- Interface en anglais.
- Migration vers Postgres si la plateforme démarre.
- Premiers éléments de la plateforme sociale.

### 18.3 Risques principaux

| Risque | Impact | Parade |
|--------|--------|--------|
| Hausse ou changement des tarifs DeepSeek | Budget dépassé | Registre (T1), grille tarifaire configurable, fenêtres configurables, fournisseurs alternatifs prêts |
| Indisponibilité de l'API DeepSeek | Ingestions bloquées | Reprise automatique avec attente progressive, bascule possible vers Gemini ou Claude par configuration |
| Qualité de l'OCR arabe | Contenu inexploitable | Méthode visuelle pour la TDM, repli DeepSeek-OCR, benchmark, signalement des pages |
| TDM mal reconstruite | Tout l'aval est faux | Deux tours, triple croisement, écran de correction, option « pause après la TDM » |
| Plan de résumés incohérent | Résumés de mauvaise qualité | Garde-fous codés, justification affichée, plan éditable |
| Glossaire non respecté en traduction | Index de mauvaise qualité | Vérification automatique après traduction |
| Docling lent ou gourmand | Jobs longs ou en échec | Tranches de pages, 4 Gio de mémoire |
| Dérive du périmètre | V1 jamais terminée | Roadmap stricte, la vitrine d'abord |
| Nom « Delonghi » | Conflit de marque | Nom définitif avant la mise en ligne |

### 18.4 Questions ouvertes

1. **Langues cibles de la traduction** : le triangle français, anglais, arabe convient-il par défaut ?
2. **Nom définitif** du projet.
3. **Livres de démo** : quels titres précis (français, anglais et arabe, du domaine public) ?
4. **Option « pause après la TDM »** : activée par défaut pour les livres arabes scannés ?
5. **Fin de fenêtre creuse en cours de traitement** : laisser finir le livre en cours, ou tout suspendre ?

---

## 19. Glossaire

| Terme | Définition |
|-------|------------|
| **Adaptateur** | Implémentation concrète d'un port pour un environnement (local, GCP) |
| **Artefact** | Fichier produit par une étape et conservé |
| **Brouillon de TDM** | Première version de la table des matières, avant vérification |
| **Cache de contexte** | Mécanisme qui facture moins cher la partie d'un prompt déjà envoyée récemment |
| **Chiffres indiens** | Chiffres arabes orientaux (٠١٢٣٤٥٦٧٨٩) utilisés dans les livres en arabe |
| **Chunk** | Passage de texte découpé pour une future indexation |
| **ColBERT** | Méthode de recherche qui compare la requête et le texte token par token (interaction tardive) |
| **Contrat de données** | Schéma stable et versionné des données échangées entre deux systèmes |
| **Cross-encoder** | Modèle qui évalue ensemble une requête et un passage pour les re-classer |
| **Décalage de pagination** | Écart entre le numéro imprimé d'une page et sa position dans le PDF |
| **Docling** | Bibliothèque open source d'IBM qui convertit des documents en données structurées |
| **Golden test** | Test qui compare une sortie à un résultat de référence validé |
| **Heures creuses** | Fenêtres horaires où l'API DeepSeek est facturée moins cher |
| **Idempotent** | Une opération qu'on peut relancer sans changer le résultat |
| **Map-reduce** | Traiter des morceaux indépendamment (map), puis combiner les résultats (reduce) |
| **Métadonnées explicites** | Informations écrites dans le livre ou dans des bases bibliographiques |
| **Métadonnées implicites** | Informations déduites du contenu (thèmes, entités, lieux) |
| **Plan de résumés** | Choix des unités à résumer, proposé par le LLM à partir de la TDM |
| **Port** | Interface abstraite par laquelle le noyau accède à un service externe |
| **Profil de traduction** | Consignes, glossaire et modèle utilisés pour traduire |
| **Recherche approximative (fuzzy)** | Comparaison de textes qui tolère de petites différences |
| **Registre de consommation** | Journal de tous les appels aux modèles, avec leurs tokens et leur coût |
| **Slug** | Identifiant lisible, en ASCII, utilisé dans les chemins et les URL |
| **TDD** | Test-Driven Development : écrire les tests avant le code |
| **TDM** | Table des matières |
| **TEI** | Text Encoding Initiative, standard XML d'encodage des textes en humanités numériques |
| **Translittération** | Passage d'un alphabet à un autre (ici, vers l'ASCII) |

---

*Fin de la v1.0. Prochaine étape : réponses aux questions du §18.4, puis découpage en tickets et rédaction du fichier `CLAUDE.md` pour le développement avec Claude Code.*
