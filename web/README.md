# Front-end

Application monopage React + TypeScript construite avec Vite, composants shadcn/ui,
TanStack Query, React Router et `pdf.js` (UI-01), hébergée sur Firebase Hosting (UI-02).

Chaque écran du §16.2 de `SPEC.md` est atteignable par une URL propre (UI-01, DEC-32,
[ADR-032](../docs/adr/ADR-032-routage-du-front.md)) : les routes sont déclarées dans
`src/routes.tsx`, et c'est là — non dans les écrans — que les données sont chargées.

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

## Schéma de configuration et presets

`config.schema.json` et `presets.json` sont **copiés** du dépôt, eux aussi versionnés.
Après toute modification de `PipelineConfig` ou de `config/presets/` :

```bash
uv run python scripts/export_schemas.py        # régénère schemas/v1/config.schema.json
uv run python scripts/export_front_config.py   # le copie en web/, avec les presets
```

Pourquoi une copie : CFG-03 exige que le panel de configuration soit construit **à partir
du JSON Schema**, qu'aucune route du §12 ne sert et que Firebase Hosting ne sert pas
(`schemas/` n'est pas dans le répertoire publié). Les presets, de leur côté, ne sont
exposés que par `GET /admin/config`, réservée à l'`admin`, alors que l'écran de dépôt ne
l'est pas ; ce sont des fichiers livrés avec l'image et non un état modifiable par l'API
(CFG-05), donc les lire à la construction est fidèle à ce qu'ils sont.

`tests/unit/web/test_ingestion.py` échoue quand l'une des deux copies dérive de sa source,
et quand elle manque — c'est la contrepartie de l'instantané.

### Artefacts

Le lecteur ne lit pas que l'API : il charge des artefacts par URL signée (NFR-20) — le
PDF original, le texte extrait page par page (`05_extract/pages.jsonl`) et les chunks.
Ces objets ne sont renvoyés par aucune route, donc n'apparaissent pas dans
`openapi.json` : leurs schémas sont exportés à part, depuis les modèles Pydantic.

```bash
uv run python scripts/export_artifact_schemas.py   # met à jour web/artifacts.openapi.json
cd web && npm run gen:api                          # régénère src/api/artifacts.d.ts
```

Le chargeur s'appelle `src/api/artifactFiles.ts` et non `artifacts.ts` : TypeScript
résout `./artifacts` vers un `.ts` avant un `.d.ts`, donc un module de ce nom rendrait
les types générés inatteignables.

### Comment le front atteint l'API

`VITE_API_BASE_URL` vaut `/api` par défaut, une base **relative** : en développement
Vite relaie vers l'API locale, et en production `web/firebase.json` réécrit `/api/**`
vers le service Cloud Run `delonghi-api`. Cette règle est placée **avant** la
réécriture `**` → `/index.html`, car Firebase applique la première règle qui
correspond : dans l'autre ordre, un appel à l'API recevrait `index.html` en 200. Front
et API partagent ainsi la même origine, donc aucune configuration CORS n'est requise.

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
