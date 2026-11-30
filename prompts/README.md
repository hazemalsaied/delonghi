# Prompts

Les prompts sont la seule source de vérité des instructions envoyées aux modèles (STEP-04, OBS-08, ADR-018). Ils ne sont jamais écrits en dur dans le code.

## Nommage

`{étape}_{nom}.v{n}.md` — par exemple `p9_summarize_map.v1.md`. Une modification de fond crée une **nouvelle version** (`v2`) ; l'ancienne est conservée tant qu'un test ou un benchmark y fait référence. Le nom et la version sont transmis à Langfuse et au registre de consommation.

## Format

1. En-tête YAML : `name`, `version`, `step`, `model_role` (`light`, `strong`, `vision`), `output_schema` (modèle Pydantic attendu), `variables`.
2. Section `## System` : consignes permanentes.
3. Section `## User` : gabarit rendu avec Jinja2 (`StrictUndefined` : une variable manquante est une erreur, ADR-022).
4. Section `## Output schema` : schéma JSON indicatif. Le schéma faisant foi est le modèle Pydantic `output_schema`, transmis au fournisseur pour la sortie structurée et validé (AI-04).

Les consignes sont rédigées en anglais, langue la plus robuste pour les modèles. La **langue de sortie** est toujours imposée par une variable (`output_language`), conformément à GEN-18 et P11.

## Ordre des blocs et cache de contexte

Pour bénéficier du cache de contexte de DeepSeek (P9-04), les éléments communs à tous les appels d'un même document (consignes, métadonnées, TDM) sont placés **en tête** du message utilisateur, et les éléments variables (texte de l'unité) **à la fin**.

## Liste

| Fichier | Étape | Rôle |
|---------|-------|------|
| `p1_preanalysis.v1.md` | P1 | light |
| `p3_metadata.v1.md` | P3 | light |
| `p4_toc_textual.v1.md` | P4 | light |
| `p4_toc_visual.v1.md` | P4 | vision |
| `p8_summary_plan.v1.md` | P8 | light |
| `p9_summarize_map.v1.md` | P9 | strong |
| `p9_summarize_reduce.v1.md` | P9 | strong |
| `p9_summarize_single.v1.md` | P9 (article) | strong |
| `p10_thematic.v1.md` | P10 | strong |
| `p11_translate.v1.md` | P11 | strong |
| `eval_summary_judge.v1.md` | Évaluation (QA-09) | strong |
| `ai04_invalid_output_retry.v1.md` | Toutes (nouvelle tentative AI-04) | — |
