# ADR-004 — DeepSeek-OCR via Vertex AI pour la vision

| Champ | Valeur |
|-------|--------|
| Statut | Remplacée par ADR-023 |
| Date | 2026-11-28 |
| Référence | DEC-04 (`SPEC.md` §20) |
| Exigences liées | `AI-02`, `P4-05`, `P5-08` |

## Contexte

Certaines tâches exigent un modèle de vision : TDM visuelle (arabe sans signets), classement des pages scannées, OCR de repli. L'API directe de DeepSeek ne propose pas d'OCR en service géré.

## Décision

Le rôle `vision` utilise DeepSeek-OCR en API gérée sur Vertex AI (`deepseek-ocr-maas`, région `us-central1`). Gemini est disponible en option.

## Alternatives écartées

- Héberger le modèle open source DeepSeek-OCR sur un GPU : plus cher à faible volume, plus complexe.
- Gemini par défaut : très bon, mais moins conforme à la préférence « DeepSeek partout ».

## Conséquences

- Données traitées aux États-Unis pour ces appels (accepté).
- Coût à la page faible, appels ciblés.
