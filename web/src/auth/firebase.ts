/**
 * Initialisation du SDK Firebase (API-02 : l'API n'accepte qu'un jeton Firebase
 * Authentication).
 *
 * La configuration vient de l'environnement de build (`VITE_FIREBASE_*`), jamais du
 * code (CFG-06) : les valeurs d'un projet Firebase web sont publiques, mais elles
 * changent d'un environnement à l'autre. Voir `web/README.md`.
 */

import { getApp, getApps, initializeApp, type FirebaseApp } from "firebase/app";
import { getAuth, type Auth } from "firebase/auth";

const configuration = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY,
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID,
};

// Le rechargement à chaud de Vite réexécute ce module : réinitialiser l'application
// lèverait, d'où la reprise de celle déjà enregistrée.
export const firebaseApp: FirebaseApp =
  getApps().length > 0 ? getApp() : initializeApp(configuration);

export const firebaseAuth: Auth = getAuth(firebaseApp);
