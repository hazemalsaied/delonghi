# ADR-030 — `lxml` autorisé dans le noyau pour la validation RelaxNG du TEI

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-12-03 |
| Référence | DEC-30 (`SPEC.md` §20) |
| Exigences liées | `P13-05` |

## Contexte

P13-05 impose que l'export TEI produit valide contre un schéma (`tei_all` ou un sous-ensemble ODD documenté dans `schemas/tei/`). La validation RelaxNG n'est pas disponible dans la bibliothèque standard de Python ; seul `lxml` (liaison vers `libxml2`) l'expose (`lxml.etree.RelaxNG`).

Le sous-ensemble ODD effectivement livré par T-037 est un schéma RelaxNG écrit et maintenu à la main (`schemas/tei/delonghi.rng`), documenté dans `schemas/tei/README.md` — la chaîne d'outillage officielle TEI (Roma, les feuilles de style `tei-xsl` pour compiler un ODD en RelaxNG) nécessite un environnement Java/XSLT non disponible dans ce dépôt ni dans son pipeline CI ; SPEC.md accepte explicitement cette alternative (« un sous-ensemble ODD documenté », P13-05).

## Décision

`lxml` est utilisé comme dépendance pure du noyau, au même titre que `rapidfuzz` (ADR-028) et `tiktoken` (ADR-029) : construction et sérialisation du XML TEI avec la bibliothèque standard (`xml.etree.ElementTree`, aucune dépendance supplémentaire pour cette partie), puis validation RelaxNG avec `lxml.etree.RelaxNG` contre `schemas/tei/delonghi.rng`, un fichier versionné du dépôt, lu directement par chemin (comme `config/pricing.yaml` ou `prompts/*.v{n}.md`). Aucun appel réseau, aucun état, fonction déterministe pour une entrée donnée — pas de port dédié.

## Alternatives écartées

- Port `TeiValidator`/`XmlValidator` dédié avec adaptateur `lxml` et faux de test : cohérent avec le traitement des bibliothèques à état externe (Docling, Tesseract, les fournisseurs de modèles), mais disproportionné pour une fonction pure (valider un document contre un schéma local versionné, sans état ni configuration par environnement) — même raisonnement que pour `rapidfuzz` (ADR-028) et `tiktoken` (ADR-029). Aurait aussi nécessité d'étendre `AdapterRegistry`/`container.py`/`local_registry` pour un seul usage, dans un ticket qui ne les a pas pour périmètre.
- Chaîne d'outillage TEI officielle (Roma, XSLT) pour compiler un ODD complet en RelaxNG : non disponible dans cet environnement (Java/XSLT), et disproportionnée pour le sous-ensemble volontairement restreint exigé par ce ticket. SPEC.md autorise explicitement un sous-ensemble ODD documenté à la main.
- Pas de validation RelaxNG automatisée (P13-05 vérifié seulement en revue manuelle) : rejeté, P13-05 est un DOIT et le ticket demande explicitement un test automatisé de conformité.

## Conséquences

- Le noyau dépend désormais de `lxml` (`pyproject.toml`) ; `.claude/rules/core.md` documente cette exception, au même titre que `rapidfuzz`/`tiktoken`.
- `schemas/tei/delonghi.rng` est un sous-ensemble volontairement restreint de TEI P5 (pas `tei_all`), couvrant exactement ce que `src/delonghi/core/steps/p13_export/tei_export.py` produit ; toute extension future de l'export TEI doit étendre ce schéma en même temps, sous peine de faire échouer la validation P13-05.
