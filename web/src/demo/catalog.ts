/**
 * Le catalogue de la démonstration, lu dans les JSON statiques (UI-03, NFR-03, ADR-014).
 *
 * C'est le seul chemin de données des écrans ouverts au `viewer` : ils n'appellent jamais
 * l'API. Le lien du projet figure sur un CV, donc la démonstration doit s'afficher
 * immédiatement, sans compte, sans démarrage à froid et sans coût par visite — ce qu'un
 * appel à l'API ne garantit pas.
 *
 * Les fichiers sont produits par `scripts/build_demo.py` et servis par Firebase Hosting
 * sous `/demo/`. Ce module nomme donc `fetch` à dessein : un fichier statique n'est pas
 * l'API et n'apparaît dans aucun schéma OpenAPI, donc le client généré ne peut pas le
 * servir (voir `FETCH_ALLOWED` dans `tests/unit/web/_front.py`).
 *
 * **Un catalogue absent n'est pas une erreur.** Les trois documents de démonstration ne
 * sont pas encore choisis (OPEN-03) : tant qu'ils ne le sont pas, le fichier peut ne pas
 * exister, et l'accueil doit l'annoncer plutôt que de montrer un écran en échec. Une
 * réponse illisible donne donc une liste vide, et non une exception.
 */

import type { components } from "@/api/schema";

type Book = components["schemas"]["Book"];

export const CATALOG_URL = "/demo/catalog.json";

/** Le catalogue, ou une liste vide s'il n'est pas publié. */
export async function loadDemoCatalog(): Promise<Book[]> {
  const response = await fetch(CATALOG_URL);
  if (!response.ok) {
    return [];
  }
  try {
    const parsed: unknown = await response.json();
    return Array.isArray(parsed) ? (parsed as Book[]) : [];
  } catch {
    // Un JSON tronqué par une publication interrompue : la vitrine dit « rien encore »,
    // ce qui est vrai, au lieu d'afficher une erreur que le visiteur ne peut pas corriger.
    return [];
  }
}
