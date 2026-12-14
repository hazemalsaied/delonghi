/**
 * Chargeur du lecteur de démonstration, pour un document donné (UI-12, UI-03, NFR-03,
 * ADR-014, T-064).
 *
 * `scripts/build_demo.py` copie chaque artefact à son chemin logique exact
 * (`runs/{slug}/…`, §6), sous `/demo/files/`, une fois pour toutes — sans URL signée à
 * renouveler, contrairement au lecteur authentifié (NFR-20, URL signée expirant en 15
 * minutes). Ce module adresse donc directement ces chemins, et c'est l'un des deux
 * seuls, avec `demo/catalog.ts`, autorisés à nommer `fetch` (`tests/unit/web/_front.py`,
 * `FETCH_ALLOWED`) : un fichier statique n'est pas l'API et le client généré ne peut
 * pas le servir.
 *
 * **Un artefact absent ne fait pas échouer l'écran.** Un document de démonstration
 * partiellement publié — ou une illustration que `build_demo.py` n'exporte pas, seuls
 * le PDF, l'extraction, les chunks et la couverture l'étant — doit rester lisible pour
 * ce qu'il a : les tableaux restent vides, et `pdfUrl` reste `undefined` quand le PDF
 * source n'a pas été exporté, exactement ce que `reader.noSource` affiche déjà pour le
 * lecteur authentifié.
 */

import { CHUNKS_FILE, PAGES_FILE, SOURCE_PDF, loadJsonl } from "@/api/artifactFiles";
import type { Chunk, PageText } from "@/api/artifactFiles";
import type { components } from "@/api/schema";

type Book = components["schemas"]["Book"];

const FILES_PREFIX = "/demo/files/";

function fileUrl(logicalPath: string): string {
  return `${FILES_PREFIX}${logicalPath}`;
}

/** Le chemin logique d'un artefact de la version courante (`runs/{slug}/v{n}/…`). */
function versionPath(book: Book, relative: string): string {
  return `runs/${book.slug}/v${book.current_version}/${relative}`;
}

/** Le chemin logique d'un artefact du document, hors version (`runs/{slug}/…`). */
function documentPath(book: Book, relative: string): string {
  return `runs/${book.slug}/${relative}`;
}

async function fileExists(logicalPath: string): Promise<boolean> {
  try {
    const response = await fetch(fileUrl(logicalPath), { method: "HEAD" });
    return response.ok;
  } catch {
    // Hors ligne, ou l'hébergement statique ne répond pas : une illustration manquante
    // n'est pas plus grave qu'un fichier qui n'a jamais été publié.
    return false;
  }
}

/** Les chemins d'illustration (images, figures) référencés par ces pages. */
function illustrationPaths(pages: PageText[]): string[] {
  const paths = new Set<string>();
  for (const page of pages) {
    for (const element of page.elements ?? []) {
      if ("path" in element && typeof element.path === "string") {
        paths.add(element.path);
      }
    }
  }
  return [...paths];
}

export type DemoReaderArtifacts = {
  pdfUrl: string | undefined;
  pages: PageText[];
  chunks: Chunk[];
  urlFor: (path: string) => string | undefined;
};

/**
 * Les artefacts du lecteur pour ce document, lus sous `/demo/files/…`.
 *
 * `urlFor` ne renvoie une adresse que pour une illustration réellement publiée : la
 * renvoyer sans vérifier afficherait une image cassée pour chacune des illustrations
 * que `build_demo.py` n'exporte pas aujourd'hui, ce qu'un visiteur de CV ne doit pas
 * voir — `PageElements` affiche déjà une légende de repli quand `urlFor` renvoie
 * `undefined`.
 */
export async function loadDemoReaderArtifacts(book: Book): Promise<DemoReaderArtifacts> {
  const sourcePath = documentPath(book, SOURCE_PDF);
  const pagesPath = versionPath(book, PAGES_FILE);
  const chunksPath = book.chunks_uri ?? versionPath(book, CHUNKS_FILE);

  const [hasSource, pages, chunks] = await Promise.all([
    fileExists(sourcePath),
    loadJsonl<PageText>(fileUrl(pagesPath)).catch(() => []),
    loadJsonl<Chunk>(fileUrl(chunksPath)).catch(() => []),
  ]);

  const checks = await Promise.all(
    illustrationPaths(pages).map(async (path) => [path, await fileExists(path)] as const),
  );
  const available = new Set(checks.filter(([, exists]) => exists).map(([path]) => path));

  return {
    pdfUrl: hasSource ? fileUrl(sourcePath) : undefined,
    pages,
    chunks,
    urlFor: (path) => (available.has(path) ? fileUrl(path) : undefined),
  };
}

/** Le document de démonstration, ou `undefined` s'il n'est pas publié (slug inconnu). */
export async function loadDemoBook(slug: string): Promise<Book | undefined> {
  try {
    const response = await fetch(`/demo/books/${slug}.json`);
    if (!response.ok) {
      return undefined;
    }
    return (await response.json()) as Book;
  } catch {
    return undefined;
  }
}
