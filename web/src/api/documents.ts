/**
 * Couche de données de la fiche, de la couverture, des traductions et des profils
 * (UI-13, UI-15, UI-17, UI-18).
 *
 * Les écrans ne parlent jamais à l'API : ils reçoivent leurs données en props et
 * remontent leurs écritures par rappel. Tous les appels vivent ici, derrière le client
 * **généré** depuis `/openapi.json` (API-04) et TanStack Query. C'est la précondition
 * d'UI-03 : T-051 pourra servir un écran au `viewer` depuis un JSON statique en ne
 * changeant que ce module.
 *
 * **Ce qu'une écriture invalide.** Trois des quatre écrans ne modifient pas seulement
 * leur propre objet : corriger une métadonnée change le document que la bibliothèque
 * affiche, rectifier la couverture change sa vignette, lancer une traduction planifie
 * l'étape P11. Chaque mutation invalide donc les requêtes concernées, sans quoi l'écran
 * continuerait d'afficher la valeur d'avant la correction.
 *
 * **Une rectification et une traduction ne renvoient pas leur résultat** : la route
 * planifie l'étape et répond `202` (ARCH-06). Ce qui est invalidé, c'est le document et
 * ses artefacts, que le worker réécrira.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  ArtifactIndex,
  loadPreanalysisPages,
  putToSignedUrl,
  type AnalyzedPage,
  type ArtifactLink,
} from "@/api/artifactFiles";
import { apiClient } from "@/api/client";
import type { components } from "@/api/schema";

type Book = components["schemas"]["Book"];
type CoverRectification = components["schemas"]["CoverRectification"];
type MetadataPatch = components["schemas"]["MetadataPatch"];
type ProfileCreate = components["schemas"]["ProfileCreate"];
type ProfileUpdate = components["schemas"]["ProfileUpdate"];
type Translation = components["schemas"]["Translation"];
type TranslationProfile = components["schemas"]["TranslationProfile"];
type TranslationRequest = components["schemas"]["TranslationRequest"];
type UsageSummary = components["schemas"]["UsageSummary"];

/** Les erreurs de l'API portent un code (`{error: {code, message}}`, API-05). */
function fail(error: unknown, fallback: string): never {
  const code = (error as { error?: { code?: string } } | undefined)?.error?.code;
  throw new Error(code ?? fallback);
}

// --- UI-13 : registre de consommation et édition des métadonnées --------------------

/** Les totaux agrégés du document (`GET /books/{slug}/usage`, USE-05). */
export function useUsage(slug: string) {
  return useQuery<UsageSummary>({
    queryKey: ["books", slug, "usage"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/books/{slug}/usage", {
        params: { path: { slug } },
      });
      return data ?? fail(error, "USAGE_UNAVAILABLE");
    },
  });
}

/**
 * Correction manuelle des métadonnées (`PATCH /books/{slug}/metadata`).
 *
 * Le corps ne porte que des valeurs nues (`{explicit, implicit}`) : la provenance
 * `manual` est posée par la route (GEN-14), et c'est pour cela qu'une prochaine passe
 * automatique ne pourra pas écraser la correction (GEN-15).
 */
export function usePatchMetadata(slug: string) {
  const queryClient = useQueryClient();
  return useMutation<Book, Error, MetadataPatch>({
    mutationFn: async (patch) => {
      const { data, error } = await apiClient.PATCH("/books/{slug}/metadata", {
        params: { path: { slug } },
        body: patch,
      });
      return data ?? fail(error, "METADATA_PATCH_FAILED");
    },
    onSuccess: (book) => {
      // Le titre et les auteurs corrigés sont ceux que la bibliothèque filtre et
      // affiche : elle doit les relire, pas seulement cette fiche.
      queryClient.setQueryData(["books", slug], book);
      void queryClient.invalidateQueries({ queryKey: ["books"] });
    },
  });
}

// --- UI-15 : vignettes de P1 et rectifications de la couverture ---------------------

/**
 * Les pages analysées par P1 d'une **version donnée** du document.
 *
 * Comme pour le lecteur, le document est passé entier : `GET /books/{slug}/artifacts`
 * liste toutes les versions de `runs/{slug}/`, et c'est `current_version` qui dit
 * laquelle lire. La version fait donc partie de la clé de cache.
 */
export function useCoverPages(book: Book | undefined) {
  const slug = book?.slug;
  const version = book?.current_version;

  return useQuery<{ pages: AnalyzedPage[]; urlFor: (path: string) => string | undefined }>({
    queryKey: ["books", slug, "preanalysis", version],
    enabled: slug !== undefined && version !== undefined,
    queryFn: async () => {
      if (slug === undefined || version === undefined) {
        throw new Error("the document must be loaded before its thumbnails");
      }
      const { data, error } = await apiClient.GET("/books/{slug}/artifacts", {
        params: { path: { slug } },
      });
      const links: ArtifactLink[] = data ?? fail(error, "ARTIFACTS_UNAVAILABLE");
      const index = new ArtifactIndex(links, slug, version);
      return { pages: await loadPreanalysisPages(index), urlFor: (path) => index.urlFor(path) };
    },
    // Les URL signées expirent (15 minutes au plus, NFR-20).
    staleTime: 10 * 60 * 1000,
  });
}

/** Une URL signée pour téléverser une image, puis l'`upload_uri` à envoyer (API-03). */
export function useUploadImage() {
  return useMutation<string, Error, File>({
    mutationFn: async (file) => {
      const { data, error } = await apiClient.POST("/uploads", {
        body: { filename: file.name },
      });
      const target = data ?? fail(error, "UPLOAD_URL_UNAVAILABLE");
      await putToSignedUrl(target.signed_url, file);
      // Seule l'URI est transmise ensuite : l'API ne reçoit jamais les octets.
      return target.upload_uri;
    },
  });
}

/**
 * Rectification de la couverture (`POST /books/{slug}/cover`, P2-04, P2-07).
 *
 * La route planifie P2 avec les paramètres de la rectification et répond `202` : la
 * nouvelle couverture n'existe qu'une fois l'étape exécutée par le worker. On invalide
 * donc le document et ses artefacts, sans rien afficher d'optimiste — une couverture
 * montrée avant d'être produite serait un mensonge court mais complet.
 */
export function useRectifyCover(slug: string) {
  const queryClient = useQueryClient();
  return useMutation<void, Error, CoverRectification>({
    mutationFn: async (rectification) => {
      const { error } = await apiClient.POST("/books/{slug}/cover", {
        params: { path: { slug } },
        body: rectification,
      });
      if (error !== undefined) {
        fail(error, "COVER_RECTIFICATION_REFUSED");
      }
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["books"] }),
  });
}

// --- UI-17 : traductions ------------------------------------------------------------

/** Les traductions du document, éventuellement pour une seule langue cible (`?lang=`). */
export function useTranslations(slug: string, lang?: string) {
  return useQuery<Translation[]>({
    queryKey: ["books", slug, "translations", lang ?? null],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/books/{slug}/translations", {
        params: { path: { slug }, query: lang === undefined ? {} : { lang } },
      });
      return data ?? fail(error, "TRANSLATIONS_UNAVAILABLE");
    },
  });
}

/** Demande la traduction d'un nœud : la route planifie P11 et répond `202` (ARCH-06). */
export function useRequestTranslation(slug: string) {
  const queryClient = useQueryClient();
  return useMutation<void, Error, TranslationRequest>({
    mutationFn: async (request) => {
      const { error } = await apiClient.POST("/books/{slug}/translations", {
        params: { path: { slug } },
        body: request,
      });
      if (error !== undefined) {
        fail(error, "TRANSLATION_REFUSED");
      }
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["books", slug] }),
  });
}

// --- UI-18 : profils de traduction --------------------------------------------------

const PROFILES_KEY = ["translation-profiles"];

export function useTranslationProfiles() {
  return useQuery<TranslationProfile[]>({
    queryKey: PROFILES_KEY,
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/translation-profiles", {});
      return data ?? fail(error, "TRANSLATION_PROFILES_UNAVAILABLE");
    },
  });
}

export function useCreateProfile() {
  const queryClient = useQueryClient();
  return useMutation<TranslationProfile, Error, ProfileCreate>({
    mutationFn: async (profile) => {
      const { data, error } = await apiClient.POST("/translation-profiles", { body: profile });
      return data ?? fail(error, "TRANSLATION_PROFILE_REFUSED");
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: PROFILES_KEY }),
  });
}

export function useUpdateProfile() {
  const queryClient = useQueryClient();
  return useMutation<TranslationProfile, Error, { id: string; patch: ProfileUpdate }>({
    mutationFn: async ({ id, patch }) => {
      const { data, error } = await apiClient.PATCH("/translation-profiles/{profile_id}", {
        params: { path: { profile_id: id } },
        body: patch,
      });
      return data ?? fail(error, "TRANSLATION_PROFILE_REFUSED");
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: PROFILES_KEY }),
  });
}

export function useDeleteProfile() {
  const queryClient = useQueryClient();
  return useMutation<void, Error, string>({
    mutationFn: async (id) => {
      const { error } = await apiClient.DELETE("/translation-profiles/{profile_id}", {
        params: { path: { profile_id: id } },
      });
      if (error !== undefined) {
        fail(error, "TRANSLATION_PROFILE_DELETE_FAILED");
      }
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: PROFILES_KEY }),
  });
}
