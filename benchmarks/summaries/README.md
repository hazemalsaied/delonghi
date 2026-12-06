# Benchmark des résumés (QA-09)

Évalue la qualité des résumés produits par P9 : un juge LLM note chaque résumé en
fidélité et en couverture, en le comparant à une base extractive naïve (TextRank
simple, `extractive.py`, pas d'embeddings — voir ADR-022 et GEN-01, qui ne concerne
que le pipeline livré, pas cet outillage de comparaison). Un échantillon est tiré au
hasard (mais de façon déterministe) pour une relecture humaine.

## Ajouter un cas

Chaque cas est une paire de fichiers dans `cases/`, de même nom :

```
cases/
  case01_source.txt     # texte source (ou un extrait représentatif), UTF-8
  case01_summary.txt    # résumé à juger (produit par P9, ou écrit à la main pour un cas de test), UTF-8
  case02_source.txt
  case02_summary.txt
  ...
```

Un résumé sans texte source correspondant, ou l'inverse, est ignoré (voir
`run.discover_cases`).

## Lancer le benchmark

```bash
uv run python -m benchmarks.summaries.run
```

Nécessite les identifiants DeepSeek (appel réel au modèle `strong`, coût facturé,
QA-06) — son test associé
(`tests/unit/summary_benchmark/test_run.py::test_benchmark_runs_over_the_real_cases`)
est donc marqué `@pytest.mark.live` et ignoré par défaut (`uv run pytest -m live`
pour le lancer explicitement). Sans cas dans `cases/`, le script écrit un rapport
vide sans appeler aucun modèle.

Avec `LANGFUSE_PUBLIC_KEY`/`LANGFUSE_SECRET_KEY` dans l'environnement (CFG-06), le
script :
- crée (ou réutilise) le jeu de données Langfuse `summary-eval`, alimenté d'un
  élément par cas (OBS-16) ;
- enregistre les scores `{cas}_fidelity`/`{cas}_coverage` sur une génération Langfuse
  explicite créée pour l'évaluation (OBS-15 — voir la docstring de
  `delonghi.adapters.providers.langfuse_datasets` pour pourquoi cette génération, et
  pas une génération historique, est « la génération concernée » ici).

Sans ces clés, le benchmark tourne quand même : la publication Langfuse est
simplement ignorée (avertissement journalisé une fois par appel manqué, jamais un
échec du benchmark).

## Quota Langfuse (OBS-18)

Le script avertit (journal, pas une erreur) si la consommation mensuelle projetée
dépasse le quota de l'offre gratuite (50 000 unités, voir
`LANGFUSE_FREE_QUOTA_UNITS_PER_MONTH`). L'estimation par défaut
(`OBSERVATIONS_PER_DOCUMENT` × `DOCUMENTS_PER_MONTH_ESTIMATE` dans `run.py`) est une
hypothèse de volume à ajuster une fois le volume réel de documents connu (OPEN-09).

## Rapport

Écrit `report.md` : un tableau fidélité/couverture par cas, leur moyenne, puis un
échantillon de cas tirés pour une relecture humaine (texte jugé, base extractive,
justification du juge) — la troisième composante de QA-09, qui ne peut pas être
entièrement automatisée.
