# ADR-003 — API directe de DeepSeek pour les modèles de langage

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-28 |
| Référence | DEC-03 (`SPEC.md` §20) |
| Exigences liées | `AI-01`, `AI-03`, `GEN-19`, `SCH-01` |

## Contexte

Les modèles de langage doivent être appelés de la même façon en local et dans le cloud. DeepSeek applique des tarifs heures pleines / heures creuses uniquement sur son API directe, et offre un cache de contexte peu coûteux.

## Décision

Le fournisseur par défaut des rôles `light` et `strong` est l'API directe de DeepSeek, via un client compatible OpenAI. Gemini et Claude restent disponibles en option via Vertex AI.

## Alternatives écartées

- DeepSeek via Vertex AI : un seul point d'entrée GCP, mais pas d'heures creuses et pas d'usage local simple.
- Gemini par défaut : bien intégré à GCP, moins conforme à la préférence « DeepSeek partout ».

## Conséquences

- Une seule clé suffit en local.
- Les textes sont envoyés aux serveurs de DeepSeek (accepté, DEC-15).
- Les tarifs de DeepSeek évoluent : grille configurable et registre de consommation indispensables.
