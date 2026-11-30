---
paths:
  - "src/delonghi/adapters/**/*.py"
---

# Règles des adaptateurs

- Un adaptateur implémente **un** port défini dans `delonghi.core.ports`. Il ne contient pas de logique métier.
- Adaptateurs `LLMProvider` et `VisionProvider` (ARCH-31, AI-01 à AI-06, OBS-06 à OBS-14) — chaque appel DOIT :
  1. ouvrir une génération via le `Tracer` (nom du prompt, version, modèle, paramètres) ;
  2. appliquer les nouvelles tentatives (STEP-08) et la validation de sortie structurée (AI-04) ;
  3. relever les tokens d'entrée, d'entrée en cache et de sortie (AI-05), ou les estimer avec `estimated: true` ;
  4. enregistrer un `UsageRecord` via `UsageLedger` (USE-01), y compris en cas d'erreur (USE-07) ;
  5. transmettre au `Tracer` le coût calculé par le ledger (OBS-07) et l'identifiant de l'enregistrement.
- Une erreur de Langfuse ne fait jamais échouer un appel (OBS-13) : journaliser en `warning`.
- DeepSeek : client OpenAI officiel avec `base_url` de l'API DeepSeek ; la génération Langfuse est créée explicitement par `ModelCallRecorder`, sans l'intégration `langfuse.openai` (OBS-09, spec 1.3.0).
- Vertex AI : point d'accès compatible OpenAI (`…/endpoints/openapi/chat/completions`) avec jeton ADC ; génération Langfuse créée explicitement (OBS-10). Vision par défaut : `deepseek-v4.1-flash-maas`, région `global` (ADR-023).
- Secrets lus uniquement depuis l'environnement (local) ou Secret Manager (cloud) (CFG-06).
- Chaque adaptateur a des tests d'intégration marqués `@pytest.mark.live`, et des tests unitaires qui rejouent des cassettes enregistrées.
