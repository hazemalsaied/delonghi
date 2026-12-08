# Front-end

Application monopage React + TypeScript construite avec Vite, composants shadcn/ui,
TanStack Query et `pdf.js` (UI-01), hébergée sur Firebase Hosting (UI-02).

## Commandes

```bash
npm install
npm run dev        # serveur de développement, API relayée sur /api
npm run typecheck  # tsc --noEmit
npm run test       # Vitest + Testing Library
npm run build      # typage puis build de production dans dist/
npm run gen:api    # régénère src/api/schema.d.ts depuis openapi.json
```

## Client de l'API

`src/api/schema.d.ts` est **généré** (API-04) et ne s'édite pas à la main. Après toute
modification des routes de l'API :

```bash
uv run python scripts/export_openapi.py   # à la racine du dépôt : met à jour web/openapi.json
cd web && npm run gen:api
```

Les deux fichiers sont versionnés, et `tests/unit/web/test_front_socle.py` échoue quand
`web/openapi.json` ne correspond plus à l'application — c'est ce qui empêche le client
TypeScript de dériver silencieusement du contrat.

Aucun appel `fetch` vers l'API ne s'écrit à la main : tout passe par `apiClient`
(`src/api/client.ts`), typé par le schéma généré.

## Configuration

Toutes les valeurs viennent de l'environnement de build, jamais du code (CFG-06). À
placer dans `web/.env.local`, qui n'est pas versionné :

| Variable | Rôle |
|----------|------|
| `VITE_FIREBASE_API_KEY` | Clé publique du projet Firebase web |
| `VITE_FIREBASE_AUTH_DOMAIN` | Domaine d'authentification Firebase |
| `VITE_FIREBASE_PROJECT_ID` | Identifiant du projet Firebase |
| `VITE_API_BASE_URL` | Base de l'API, `/api` par défaut |
| `VITE_API_PROXY_TARGET` | Cible du relais de développement, `http://127.0.0.1:8000` par défaut |

## Internationalisation

L'interface est en français (UI-04), mais aucun libellé n'est écrit dans un composant :
tout passe par `src/i18n/fr.json` et `useT()`. Une clé absente est rendue telle quelle,
pour qu'un libellé manquant se voie. Ajouter une langue : déposer un `<locale>.json` à
côté de `fr.json` et l'inscrire dans `MESSAGES` (`src/i18n/index.tsx`).

Deux tests gardent la règle : `test_components_contain_no_hardcoded_visible_text`
refuse un texte visible écrit en dur dans du JSX, et `test_no_translation_key_is_orphan`
refuse une clé de traduction qui ne sert plus.

## Tests

Les tests de comportement sont en Vitest, à côté des composants. La **traçabilité** des
exigences du front est assurée par `tests/unit/web/test_front_socle.py` : `scripts/trace.py`
ne lit les identifiants d'exigences que dans les docstrings des tests Python, donc un
test Vitest est invisible pour lui. Les deux suites tournent dans la CI (`.github/workflows/ci.yml`).
