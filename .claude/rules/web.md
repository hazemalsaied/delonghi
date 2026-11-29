---
paths:
  - "web/**/*"
---

# Règles du front-end

- React + TypeScript strict + Vite, composants shadcn/ui, TanStack Query (UI-01).
- Le client API est **généré** depuis `/openapi.json` (API-04). Ne jamais écrire d'appel `fetch` à la main vers l'API.
- Les écrans accessibles au `viewer` lisent **uniquement** les JSON statiques de démonstration, jamais l'API (UI-03, NFR-03).
- Le panel de configuration est construit à partir de `schemas/v1/config.schema.json` (CFG-03). Ne pas dupliquer les options dans le code.
- Tout texte affiché passe par les fichiers de traduction (UI-04). Interface en français.
- Contenu arabe ou mixte : `dir="auto"` sur les conteneurs de texte (NFR-ML-04).
- Tout contenu généré par un modèle est visuellement identifié (UI-05).
- Les identifiants d'exigences UI sont cités dans les tests de composants (Vitest + Testing Library).
