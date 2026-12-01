# ADR-028 — `rapidfuzz` autorisé dans le noyau pour P6

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-12-01 |
| Référence | DEC-28 (`SPEC.md` §20) |
| Exigences liées | `P6-01`, `P6-02` |

## Contexte

P6-01 impose une recherche approximative des titres par `rapidfuzz` (score `token_set_ratio`). `rapidfuzz` figure pourtant dans la liste des imports interdits au noyau (`.claude/rules/core.md`), sauf exception explicite par ADR — la même règle qui autorise déjà `anyascii`, `pydantic`, `pyyaml` et `jinja2` (ADR-022) comme utilitaires purs.

`rapidfuzz` ne fait ni réseau, ni accès disque, ni appel à un service externe : c'est une fonction pure (texte normalisé en entrée, score en sortie), déterministe (STEP-03), dont le binding C n'a pas de configuration ou d'état à faire varier selon l'environnement (local/GCP). Un port dédié (`Fuzzy`, évoqué par le ticket T-027) imposerait un faux dans `tests/fakes/` qui ne ferait que rejouer `rapidfuzz` lui-même, sans gagner en isolation : les tests du noyau peuvent appeler la bibliothèque réelle directement, aussi vite et de façon aussi déterministe qu'un faux.

## Décision

`rapidfuzz` est ajouté à la liste des utilitaires purs autorisés dans `delonghi.core`, au même titre que `pyyaml`/`jinja2` (ADR-022) et `anyascii`. Il est utilisé directement par `delonghi.core.toc.matching` pour la correspondance approximative de P6, sans port ni adaptateur.

## Alternatives écartées

- Port `Fuzzy` dédié avec adaptateur local : cohérent avec le traitement des autres bibliothèques lourdes (Docling, Tesseract, Pillow), mais celles-ci ont un état ou une configuration (modèles, binaire externe, format d'image) qu'un faux isole utilement en test ; `rapidfuzz` n'en a pas, donc le port n'ajoute que du code à maintenir pour reproduire une fonction pure.

## Conséquences

- Le noyau dépend désormais de `rapidfuzz` (`pyproject.toml`) ; `.claude/rules/core.md` est mis à jour pour l'ajouter à la liste des exceptions.
- Les tests de `delonghi.core.toc.matching` appellent `rapidfuzz` réellement, sans faux à maintenir ni à synchroniser.
