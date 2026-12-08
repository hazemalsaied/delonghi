/**
 * Couche de données de la bibliothèque et du lecteur (UI-11, UI-12).
 *
 * Les écrans ne parlent jamais à l'API : ils reçoivent leurs données en props, et
 * c'est ici que les appels ont lieu, derrière TanStack Query. C'est la précondition
 * d'UI-03 — T-051 pourra alimenter les écrans accessibles au `viewer` par des JSON
 * statiques en ne remplaçant que ces hooks, sans toucher aux écrans.
 */

import { useQuery } from "@tanstack/react-query";

import { apiClient } from "@/api/client";
import {
  ArtifactIndex,
  SOURCE_PDF,
  loadChunks,
  loadPages,
  type Chunk,
  type PageText,
} from "@/api/artifactFiles";
import type { components } from "@/api/schema";

type Book = components["schemas"]["Book"];

/** Les erreurs de l'API portent un code (`{error: {code, message}}`, API-05). */
function fail(error: unknown, fallback: string): never {
  const code = (error as { error?: { code?: string } } | undefined)?.error?.code;
  throw new Error(code ?? fallback);
}

export function useBooks() {
  return useQuery<Book[]>({
    queryKey: ["books"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/books", {});
      return data ?? fail(error, "BOOKS_UNAVAILABLE");
    },
  });
}

export function useBook(slug: string) {
  return useQuery<Book>({
    queryKey: ["books", slug],
    // Un slug vide partirait sur `/books/`, que FastAPI redirige vers la liste : le
    // client rangerait un tableau de documents là où il attend un document. Le cas se
    // présente quand le slug dépend d'une autre requête encore en vol.
    enabled: slug !== "",
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/books/{slug}", {
        params: { path: { slug } },
      });
      return data ?? fail(error, "DOCUMENT_NOT_FOUND");
    },
  });
}

/** Le PDF, le texte extrait et les chunks, tous obtenus par URL signée (NFR-20). */
export type ReaderArtifacts = {
  pdfUrl: string | undefined;
  pages: PageText[];
  chunks: Chunk[];
  urlFor: (path: string) => string | undefined;
};

/**
 * Les artefacts du lecteur, pour **une version donnée** du document.
 *
 * Le document est passé entier plutôt que son seul slug : la route liste toutes les
 * versions de `runs/{slug}/`, et c'est `current_version` qui dit laquelle lire. La
 * version fait donc partie de la clé de cache, sinon une réingestion servirait les
 * artefacts de l'ancienne version depuis le cache.
 */
export function useReaderArtifacts(book: Book | undefined) {
  const slug = book?.slug;
  const version = book?.current_version;

  return useQuery<ReaderArtifacts>({
    queryKey: ["books", slug, "artifacts", version],
    enabled: slug !== undefined && version !== undefined,
    queryFn: async () => {
      if (slug === undefined || version === undefined) {
        throw new Error("the document must be loaded before its artifacts");
      }
      const { data, error } = await apiClient.GET("/books/{slug}/artifacts", {
        params: { path: { slug } },
      });
      const links = data ?? fail(error, "ARTIFACTS_UNAVAILABLE");
      const index = new ArtifactIndex(links, slug, version);
      const [pages, chunks] = await Promise.all([
        loadPages(index),
        loadChunks(index, book?.chunks_uri),
      ]);
      return {
        pdfUrl: index.documentFile(SOURCE_PDF),
        pages,
        chunks,
        urlFor: (path: string) => index.urlFor(path),
      };
    },
    // Les URL signées expirent (15 minutes au plus, NFR-20) : mieux vaut les
    // redemander que de laisser le lecteur afficher des images mortes.
    staleTime: 10 * 60 * 1000,
  });
}
