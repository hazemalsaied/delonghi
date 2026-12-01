# ADR-029 — `tiktoken` autorisé dans le noyau pour le comptage de tokens

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-12-01 |
| Référence | DEC-29 (`SPEC.md` §20) |
| Exigences liées | `P7-05`, `P9-06`, `P9-09` |

## Contexte

P7-05 impose que `tokens_own`/`tokens_total` de chaque nœud de structure soient calculés « avec le tokenizer du modèle `strong` » (DeepSeek, ADR-005/ADR-023) ; P9-06/P9-09 reprendront le même besoin pour les longueurs de résumés exprimées en tokens. DeepSeek expose un point d'accès compatible OpenAI (ADR-023) mais ne publie pas de bibliothèque de tokenisation dédiée, offline, installable sans réseau.

AI-05 admet déjà, pour l'estimation d'usage (`UsageLedger`), une approximation par nombre de caractères quand le tokenizer du fournisseur n'est pas disponible. Mais P7-05/P9-06/P9-09 ont besoin d'un compte de tokens cohérent entre les nœuds d'un même document (pour la somme `tokens_own` + enfants = `tokens_total`) et d'un budget réaliste pour les longueurs cibles de résumé : une approximation par caractères serait trop grossière, en particulier pour l'arabe (ratio caractères/token très différent du français/anglais).

## Décision

`tiktoken` (encodage `cl100k_base`, la même famille que les modèles compatibles OpenAI) est utilisé comme approximation du tokenizer de DeepSeek, directement dans le noyau, au même titre que `rapidfuzz` (ADR-028) : fonction pure et déterministe. `src/delonghi/core/tokens.py` expose `count_tokens(text: str) -> int`, utilisé par P7 (et plus tard P9).

**Précision importante, découverte à l'implémentation** : `tiktoken.get_encoding("cl100k_base")` télécharge son fichier de rangs BPE (~1,6 Mo) depuis `openaipublic.blob.core.windows.net` au premier appel, et le met en cache localement (`TIKTOKEN_CACHE_DIR`, ou `$TMPDIR/data-gym-cache` par défaut) — ce n'est donc pas, par défaut, « sans réseau ». Pour respecter QA-06 (aucun appel réseau hors test `@pytest.mark.live`) de façon garantie, et pas seulement « en pratique si le cache est déjà chaud », ce fichier est **vendu dans le dépôt** (`src/delonghi/core/data/tiktoken_cache/<sha1 de l'URL>`, vérifié par `tiktoken` lui-même via son hash attendu) ; `tokens.py` fixe `TIKTOKEN_CACHE_DIR` sur ce dossier avant le premier appel. Aucun téléchargement n'a donc lieu, ni en local, ni en CI, ni dans l'image Docker.

## Alternatives écartées

- Port `Tokenizer` dédié avec adaptateur(s) par fournisseur et faux de test : cohérent avec le traitement des bibliothèques à état (Docling, Tesseract), mais `tiktoken` n'a ni état ni configuration variable par environnement ; le port n'ajouterait que du code à maintenir pour reproduire une fonction pure, comme déjà noté pour `rapidfuzz` (ADR-028).
- Approximation par nombre de caractères (AI-05) : suffisante pour une estimation de coût approximative, insuffisante pour une somme exacte `tokens_own`/`tokens_total` sur l'arbre et pour des budgets de longueur fiables, notamment en arabe.

## Conséquences

- Le noyau dépend désormais de `tiktoken` (`pyproject.toml`) ; `.claude/rules/core.md` et `tests/unit/test_scaffold.py` (`FORBIDDEN_CORE_IMPORTS`, bien que `tiktoken` n'y figurait pas) documentent cette exception.
- Le compte de tokens est une approximation du tokenizer réel de DeepSeek, pas une valeur exacte garantie par le fournisseur ; acceptable pour des bornes de structure et des budgets de longueur, pas pour la facturation (qui reste celle rapportée par le fournisseur, AI-05).
