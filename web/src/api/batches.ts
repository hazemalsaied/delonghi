/**
 * Couche de données des batchs (UI-22 seconde moitié, SEQ-10, SEQ-13).
 *
 * `GET /batches` est la route qui rend un `batch_id` **découvrable** : avant SEQ-13,
 * l'identifiant d'un lot n'existait que dans la réponse de `POST /batches` au lancement
 * (UI-19), perdue dès que l'écran était quitté — la revue groupée était donc
 * inatteignable, alors que `POST /batches/{id}/validate` était déjà implémentée.
 *
 * **Ce que la validation groupée invalide.** Valider fait passer les documents en
 * `generation_scheduled` (SEQ-07). La liste du batch, le décompte des documents en
 * attente et la bibliothèque sont donc périmés dès l'écriture. Sans invalidation, l'écran
 * continuerait de proposer de valider des documents déjà validés, et la validation
 * suivante serait refusée **pour tout le lot** — la route vérifie l'état de tous les
 * slugs avant d'écrire (SEQ-10, SEQ-12).
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/api/client";
import type { components } from "@/api/schema";

type BatchSummary = components["schemas"]["BatchSummary"];
type BatchView = components["schemas"]["BatchView"];

/** Les erreurs de l'API portent un code (`{error: {code, message}}`, API-05). */
function fail(error: unknown, fallback: string): never {
  const code = (error as { error?: { code?: string } } | undefined)?.error?.code;
  throw new Error(code ?? fallback);
}

export function useBatches() {
  return useQuery<BatchSummary[]>({
    queryKey: ["batches"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/batches", {});
      return data ?? fail(error, "BATCHES_UNAVAILABLE");
    },
  });
}

export function useBatch(batchId: string) {
  return useQuery<BatchView>({
    queryKey: ["batches", batchId],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/batches/{batch_id}", {
        params: { path: { batch_id: batchId } },
      });
      return data ?? fail(error, "BATCH_NOT_FOUND");
    },
  });
}

/**
 * Validation groupée : **un** appel portant tous les slugs cochés (SEQ-10).
 *
 * Une boucle d'appels `POST /books/{slug}/validate` ne serait pas « une seule action » :
 * elle laisserait le lot à moitié validé si l'un des documents était refusé.
 *
 * `changed` reste vide : la revue groupée ne modifie ni la table des matières ni le plan
 * d'aucun document. Ce que les revues individuelles ont corrigé est déjà inscrit dans
 * `Validation.changed`, et la route le fusionne (SEQ-05).
 */
export function useValidateBatch(batchId: string) {
  const queryClient = useQueryClient();
  return useMutation<string[], Error, string[]>({
    mutationFn: async (slugs) => {
      const { data, error } = await apiClient.POST("/batches/{batch_id}/validate", {
        params: { path: { batch_id: batchId } },
        body: { slugs, changed: [] },
      });
      return data?.validated ?? fail(error, "BATCH_VALIDATION_REFUSED");
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["batches", batchId] });
      void queryClient.invalidateQueries({ queryKey: ["batches"], exact: true });
      void queryClient.invalidateQueries({ queryKey: ["books"] });
    },
  });
}
