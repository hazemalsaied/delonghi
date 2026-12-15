# ADR-023 — Vision par DeepSeek-V4.1-Flash géré sur Vertex AI

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-30 |
| Référence | DEC-23 (`SPEC.md` §20) — remplace ADR-004 (DEC-04) |
| Exigences liées | `AI-02`, `AI-03`, `ARCH-23`, `P4-05`, `P5-08`, `OBS-10`, `INF-03` |

## Contexte

ADR-004 retenait DeepSeek-OCR en API gérée sur Vertex AI (`deepseek-ocr-maas`, `us-central1`). Au 2026-11-30, la documentation officielle des modèles gérés (MaaS) ne liste plus DeepSeek-OCR : le seul modèle DeepSeek géré est DeepSeek-V4.1-Flash (`deepseek-v4.1-flash-maas`), multimodal (texte et image en entrée), sortie structurée prise en charge, région `global` uniquement. DeepSeek-OCR n'existe plus dans Model Garden qu'en modèle à déployer soi-même. Des sources secondaires datent son retrait au 21/10/2026, sans confirmation officielle. La fiche officielle de DeepSeek-V4.1-Flash indique une disponibilité « jusqu'au moins au 28 novembre 2026 », éventuellement prolongée.

## Décision

- Le rôle `vision` utilise par défaut DeepSeek-V4.1-Flash géré sur Vertex AI (`deepseek-v4.1-flash-maas`, région `global`).
- L'adaptateur `vertex` appelle le point d'accès compatible OpenAI de Vertex AI (`https://aiplatform.googleapis.com/v1/projects/{projet}/locations/{région}/endpoints/openapi/chat/completions`) avec le client `openai` déjà utilisé pour DeepSeek, et un jeton obtenu par les identifiants Google par défaut (ADC, bibliothèque `google-auth`).
- Le modèle et la région restent configurables (AI-03) : un changement de modèle géré ne demande qu'une modification de `config/default.yaml` et de `config/pricing.yaml`.

## Alternatives écartées

- Conserver `deepseek-ocr-maas` : absent de la liste officielle des modèles gérés, probablement retiré.
- Déployer DeepSeek-OCR soi-même sur GPU (Model Garden) : coût fixe élevé pour un usage ponctuel (repli désactivé par défaut, DEC-21).
- SDK `google-genai` : n'apporte rien pour les modèles ouverts via le point d'accès compatible OpenAI, et ajoute une seconde mécanique d'appel.

## Conséquences

- Facturation au token (pas à la page) ; prix relevés sur la page des tarifs des modèles partenaires, à confirmer.
- Modèle généraliste multimodal plutôt que spécialisé OCR : la qualité sur l'arabe scanné n'est plus mesurée par un benchmark dédié (QA-08 supprimée en v1.22.0, le projet y renonce), seulement observée à l'usage.
- Disponibilité non garantie au-delà du 28/11/2026 : surveiller les notes de version et les dépréciations de Vertex AI ; le format exact des images (`image_url` en URI `data:`) est à confirmer par le test `live`.
