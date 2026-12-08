/**
 * Couche de données de la revue : TDM, plan de résumés et validation (UI-14, UI-16, UI-22).
 *
 * Les écrans et les composants ne parlent jamais à l'API : ils reçoivent leurs données
 * en props et remontent leurs écritures par rappel. Tous les appels vivent ici, derrière
 * le client **généré** (API-04) et TanStack Query.
 *
 * **Ce que chaque écriture invalide est le point délicat de ce module.** Corriger la TDM
 * relance P7 et P8 et laisse le document en revue (SEQ-06) : le plan de résumés affiché
 * devient donc périmé, et la synthèse de revue avec lui. Valider fait passer le document
 * en `generation_scheduled` (SEQ-07). Dans les deux cas ce n'est pas seulement l'objet
 * modifié qui change, et un cache non invalidé montrerait un plan reconstruit entre-temps
 * par le worker comme s'il était encore celui qu'on vient de lire.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ArtifactIndex, SOURCE_PDF, type ArtifactLink } from "@/api/artifactFiles";
import { apiClient } from "@/api/client";
import type { components } from "@/api/schema";

type Book = components["schemas"]["Book"];
type DocumentKind = components["schemas"]["DocumentKind"];
type PlanInput = components["schemas"]["PlanInput"];
type ReviewSummary = components["schemas"]["ReviewSummary"];
type SummaryPlan = components["schemas"]["SummaryPlan"];
type TocEntryInput = components["schemas"]["TocEntryInput"];
type TocView = components["schemas"]["TocView"];

/** Les erreurs de l'API portent un code (`{error: {code, message}}`, API-05). */
function fail(error: unknown, fallback: string): never {
  const code = (error as { error?: { code?: string } } | undefined)?.error?.code;
  throw new Error(code ?? fallback);
}

/** Tout ce que la revue d'un document invalide : le document, sa TDM, son plan. */
function invalidateReview(queryClient: ReturnType<typeof useQueryClient>, slug: string): void {
  void queryClient.invalidateQueries({ queryKey: ["books", slug] });
  void queryClient.invalidateQueries({ queryKey: ["books"], exact: true });
}

// --- UI-22 : synthèse de revue et validation ----------------------------------------

/**
 * La synthèse de revue : TDM, plan, alertes et pages à faible confiance (§12).
 *
 * Les pages à faible confiance viennent de l'artefact de P5, lu par le serveur : avec le
 * repli vision désactivé — le défaut —, P5 marque la page qu'il a mal lue au lieu de la
 * retraiter, et P5-08 exige qu'elle soit signalée ici.
 */
export function useReview(slug: string) {
  return useQuery<ReviewSummary>({
    queryKey: ["books", slug, "review"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/books/{slug}/review", {
        params: { path: { slug } },
      });
      return data ?? fail(error, "REVIEW_UNAVAILABLE");
    },
  });
}

/**
 * « Valider et lancer la génération » (SEQ-04, SEQ-05, SEQ-07).
 *
 * `changed` liste ce qui a été modifié pendant la revue (SEQ-05). Le serveur le fusionne
 * avec ce que les corrections ont déjà enregistré, donc l'écran n'a pas à se souvenir de
 * tout : il déclare ce qu'il sait.
 */
export function useValidate(slug: string) {
  const queryClient = useQueryClient();
  return useMutation<Book, Error, string[]>({
    mutationFn: async (changed) => {
      const { data, error } = await apiClient.POST("/books/{slug}/validate", {
        params: { path: { slug } },
        body: { changed },
      });
      return data ?? fail(error, "VALIDATION_REFUSED");
    },
    onSuccess: () => invalidateReview(queryClient, slug),
  });
}

/** Le type du document, modifiable pendant la revue (P3-10, SEQ-05). */
export function usePatchDocumentKind(slug: string) {
  const queryClient = useQueryClient();
  return useMutation<Book, Error, DocumentKind>({
    mutationFn: async (document_kind) => {
      const { data, error } = await apiClient.PATCH("/books/{slug}/document-kind", {
        params: { path: { slug } },
        body: { document_kind },
      });
      return data ?? fail(error, "DOCUMENT_KIND_REFUSED");
    },
    // Passer de `article` à `book` relance P4 à P8 : la TDM et le plan affichés ne sont
    // plus ceux que le worker va produire.
    onSuccess: () => invalidateReview(queryClient, slug),
  });
}

// --- UI-14 : table des matières ------------------------------------------------------

/** La TDM vérifiée et les URL signées des images de ses pages (§12, NFR-20). */
export function useToc(slug: string) {
  return useQuery<TocView>({
    queryKey: ["books", slug, "toc"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/books/{slug}/toc", {
        params: { path: { slug } },
      });
      return data ?? fail(error, "TOC_UNAVAILABLE");
    },
    // Les URL signées des images expirent (15 minutes au plus, NFR-20).
    staleTime: 10 * 60 * 1000,
  });
}

/**
 * Remplace la TDM corrigée à la main (SEQ-06).
 *
 * Le corps ne porte que ce qu'un humain édite : ni `source`, ni `match_score`, ni
 * `matched_text`. La provenance est posée par le noyau, et les deux autres sont les
 * mesures de P6 — un client qui les renverrait écraserait ce que P6 a constaté par ce
 * qu'il croit, et une entrée corrigée perdrait la trace de la raison pour laquelle elle
 * avait été signalée.
 */
export function useReplaceToc(slug: string) {
  const queryClient = useQueryClient();
  return useMutation<Book, Error, TocEntryInput[]>({
    mutationFn: async (entries) => {
      const { data, error } = await apiClient.PUT("/books/{slug}/toc", {
        params: { path: { slug } },
        body: { entries },
      });
      return data ?? fail(error, "TOC_REFUSED");
    },
    // SEQ-06 : la correction relance P7 et P8, donc le plan de résumés affiché est périmé.
    onSuccess: () => invalidateReview(queryClient, slug),
  });
}

// --- UI-16 : plan de résumés ---------------------------------------------------------

export function useSummaryPlan(slug: string) {
  return useQuery<SummaryPlan>({
    queryKey: ["books", slug, "summary-plan"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/books/{slug}/summary-plan", {
        params: { path: { slug } },
      });
      return data ?? fail(error, "SUMMARY_PLAN_UNAVAILABLE");
    },
  });
}

/**
 * Enregistre un plan révisé — fusions, scissions, renommages (P8-08).
 *
 * Un plan qui viole un invariant est **refusé** par le serveur (`INVALID_SUMMARY_PLAN`),
 * pas réparé : réparer jetterait silencieusement les fusions qu'on vient de faire. Le
 * code remonte donc jusqu'à l'écran, qui doit l'afficher.
 */
export function useReplaceSummaryPlan(slug: string) {
  const queryClient = useQueryClient();
  return useMutation<SummaryPlan, Error, PlanInput>({
    mutationFn: async (plan) => {
      const { data, error } = await apiClient.PUT("/books/{slug}/summary-plan", {
        params: { path: { slug } },
        body: { plan },
      });
      return data ?? fail(error, "INVALID_SUMMARY_PLAN");
    },
    onSuccess: () => invalidateReview(queryClient, slug),
  });
}

// --- le PDF source, pour montrer une page ------------------------------------------

/**
 * L'URL signée du PDF original, pour afficher une page quelconque (UI-14, UI-22).
 *
 * Aucune étape ne rend l'image d'une page arbitraire : P1 ne fait des vignettes que des
 * premières et dernières pages (P1-01, P1-02), P4 des pages de TDM, P2 de la couverture.
 * La page d'une entrée de TDM, ou une page à faible confiance au milieu du corps, est
 * donc dessinée par `pdf.js` depuis l'original — ce que fait déjà `PdfPane`.
 */
export function useSourcePdf(book: Book | undefined) {
  const slug = book?.slug;

  return useQuery<string | undefined>({
    queryKey: ["books", slug, "source-pdf"],
    enabled: slug !== undefined,
    queryFn: async () => {
      if (slug === undefined) {
        throw new Error("the document must be loaded before its source PDF");
      }
      const { data, error } = await apiClient.GET("/books/{slug}/artifacts", {
        params: { path: { slug } },
      });
      const links: ArtifactLink[] = data ?? fail(error, "ARTIFACTS_UNAVAILABLE");
      // `source.pdf` est hors version (`runs/{slug}/source.pdf`) : c'est le même fichier
      // pour toutes les versions du document.
      return new ArtifactIndex(links, slug, book?.current_version ?? 1).documentFile(SOURCE_PDF);
    },
    staleTime: 10 * 60 * 1000,
  });
}
