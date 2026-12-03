---
paths:
  - "src/delonghi/core/**/*.py"
---

# Règles du noyau (`delonghi.core`)

- Aucun import de : `google.*`, `firebase_admin`, `langfuse`, `openai`, `docling`, `tesserocr`, `pypdfium2` hors des modules explicitement autorisés par un ADR. Les dépendances lourdes passent par un port. Exception : les utilitaires purs (`anyascii`, `pydantic`, `pyyaml`, `jinja2` — ADR-022 ; `rapidfuzz` — ADR-028 ; `tiktoken` — ADR-029 ; `lxml` — ADR-030, validation RelaxNG uniquement) sont autorisés.
- Une étape = un module `src/delonghi/core/steps/p{N}_{name}.py` (ou un paquet `p{N}_{name}/` pour une étape en plusieurs modules) exposant une classe conforme au protocole `Step` (STEP-01) : `id`, `name`, `depends_on`, `run(ctx) -> StepResult`.
- Une étape lit et écrit **uniquement** via `ctx.storage` (STEP-02), sous `runs/{slug}/v{n}/{NN}_{dossier}/` (dossiers de NAM-10, voir `paths.STEP_DIRS`). Utilise les helpers de chemins de `delonghi.core.paths`, jamais de chaîne construite à la main.
- Idempotence (STEP-03) : pas d'aléatoire, pas d'horloge système (utilise `ctx.clock`), température des modèles issue de la configuration.
- Prompts chargés depuis `prompts/` par `PromptRegistry`, avec leur nom et leur version transmis au `LLMProvider` (STEP-04, OBS-06).
- Toute sortie persistée déclare `schema_version` (DATA-03).
- Toute valeur produite porte sa provenance (`extracted`, `external`, `generated`, `manual`) (GEN-14). Une valeur `manual` n'est jamais écrasée (GEN-15).
- Erreurs : lever des exceptions typées héritant de `DelonghiError` avec un `code`. Ne jamais avaler une exception silencieusement.
- Texte : ne jamais modifier le texte original. La normalisation (`delonghi.core.text.normalize`) sert uniquement aux comparaisons (NFR-ML-03).
