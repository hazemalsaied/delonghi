/**
 * Client de l'API (API-04) : typé par `schema.d.ts`, **généré** depuis
 * `web/openapi.json`. Aucun appel `fetch` écrit à la main vers l'API ne doit
 * exister ailleurs dans le front — un chemin ou un corps erroné doit être une erreur
 * de compilation, pas une surprise à l'exécution.
 *
 * Le jeton d'identité Firebase est ajouté par un intercepteur (API-02). Il est relu à
 * chaque appel plutôt que mémorisé : Firebase le renouvelle toutes les heures, et un
 * jeton capturé une fois pour toutes finirait par être refusé.
 */

import createClient, { type Middleware } from "openapi-fetch";

import { firebaseAuth } from "@/auth/firebase";

import type { paths } from "./schema";

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "/api";

const authorization: Middleware = {
  async onRequest({ request }) {
    const token = await firebaseAuth.currentUser?.getIdToken();
    if (token !== undefined) {
      request.headers.set("Authorization", `Bearer ${token}`);
    }
    return request;
  },
};

export const apiClient = createClient<paths>({
  baseUrl: BASE_URL,
  // `openapi-fetch` mémorise `globalThis.fetch` à la création du client, donc à
  // l'import de ce module. On le résout à chaque appel : sinon l'ordre des imports
  // déciderait quel `fetch` est utilisé pour toute la vie de l'application, et un
  // `fetch` remplacé ensuite (un test, un instrument de mesure) serait ignoré.
  fetch: (request) => globalThis.fetch(request),
});
apiClient.use(authorization);
