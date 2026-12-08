/**
 * Couche de données de l'administration (UI-21, ROLE-05).
 *
 * Cinq volets, cinq lectures distinctes : la file des demandes, les utilisateurs, la
 * configuration par défaut, les profils de traduction et le tableau de bord. Elles sont
 * séparées parce qu'elles échouent séparément — une panne du tableau de bord, qui agrège
 * tout l'état et toute la consommation, ne doit pas emporter la file des demandes, qui
 * est la seule chose qu'un `tester` attend.
 *
 * **Ce que chaque écriture invalide.** Approuver une demande crée un job et fait passer
 * la demande à `approved` : la file et la bibliothèque sont périmées. Refuser change le
 * statut. Modifier un utilisateur change ce que la liste affiche, et son rôle change ce
 * que l'interface propose à cet utilisateur — donc `GET /me` aussi, s'il s'agit de
 * soi-même. Enregistrer la configuration par défaut change la configuration effective
 * rendue par `GET /admin/config` (DATA-13). Sans ces invalidations, l'écran continuerait
 * de proposer d'approuver une demande déjà approuvée, que l'API refuserait.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/api/client";
import type { components } from "@/api/schema";

type IngestionRequest = components["schemas"]["IngestionRequest"];
type User = components["schemas"]["User"];
type UserUpdate = components["schemas"]["UserUpdate"];
type ApproveBody = components["schemas"]["ApproveBody"];
type ConfigView = components["schemas"]["ConfigView"];
type Dashboard = components["schemas"]["Dashboard"];

/** Les erreurs de l'API portent un code (`{error: {code, message}}`, API-05). */
function fail(error: unknown, fallback: string): never {
  const code = (error as { error?: { code?: string } } | undefined)?.error?.code;
  throw new Error(code ?? fallback);
}

export function useRequests() {
  return useQuery<IngestionRequest[]>({
    queryKey: ["requests"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/requests", {});
      return data ?? fail(error, "REQUESTS_UNAVAILABLE");
    },
  });
}

/**
 * Approbation d'une demande (ROLE-05) : c'est l'`admin` qui fixe la configuration du job
 * créé, et le corps la porte. Un corps vide lancerait l'ingestion sur la configuration
 * par défaut sans que personne l'ait choisie.
 */
export function useApproveRequest() {
  const queryClient = useQueryClient();
  return useMutation<unknown, Error, { id: string; body: ApproveBody }>({
    mutationFn: async ({ id, body }) => {
      // Les quatre champs d'`ApproveBody` nommés un par un : ce qui part est ainsi
      // visible, et un champ ajouté au contrat ne voyage pas sans qu'on l'ait voulu.
      const { config, preset, llm_schedule, review_gate } = body;
      const { data, error } = await apiClient.POST("/requests/{request_id}/approve", {
        params: { path: { request_id: id } },
        body: { config, preset, llm_schedule, review_gate },
      });
      return data ?? fail(error, "REQUEST_APPROVAL_REFUSED");
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["requests"] });
      // L'approbation crée un document et un job (ROLE-02) : la bibliothèque change.
      void queryClient.invalidateQueries({ queryKey: ["books"] });
    },
  });
}

/** Refus motivé : `reason` est obligatoire, et c'est la seule explication que le demandeur recevra. */
export function useRejectRequest() {
  const queryClient = useQueryClient();
  return useMutation<unknown, Error, { id: string; reason: string }>({
    mutationFn: async ({ id, reason }) => {
      const { data, error } = await apiClient.POST("/requests/{request_id}/reject", {
        params: { path: { request_id: id } },
        body: { reason },
      });
      return data ?? fail(error, "REQUEST_REJECTION_REFUSED");
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["requests"] });
    },
  });
}

export function useUsers() {
  return useQuery<User[]>({
    queryKey: ["admin", "users"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/admin/users", {});
      return data ?? fail(error, "USERS_UNAVAILABLE");
    },
  });
}

/**
 * Les seules clés de `UserUpdate` qui voyagent : celles qui ont été posées.
 *
 * La route applique `model_dump(exclude_unset=True)` : ce que le client omet reste
 * intact. Reconstruire le corps champ par champ garantit qu'un `role`, un `quotas` ou un
 * `disabled` laissé indéfini n'est pas envoyé — donc qu'on n'écrase pas les quotas d'un
 * utilisateur dont on ne change que le rôle.
 */
function partial(patch: UserUpdate): UserUpdate {
  const { role, quotas, disabled } = patch;
  const body: UserUpdate = {};
  if (role !== undefined) {
    body.role = role;
  }
  if (quotas !== undefined) {
    body.quotas = quotas;
  }
  if (disabled !== undefined) {
    body.disabled = disabled;
  }
  return body;
}

/**
 * Modification partielle d'un utilisateur (ROLE-05, ROLE-14).
 *
 * Le corps ne porte que les champs modifiés : `UserUpdate` les a tous facultatifs et la
 * route fusionne (`model_dump(exclude_unset=True)`). Envoyer l'utilisateur entier
 * écraserait les quotas de quelqu'un dont on ne change que le rôle.
 */
export function useUpdateUser() {
  const queryClient = useQueryClient();
  return useMutation<User, Error, { id: string; patch: UserUpdate }>({
    mutationFn: async ({ id, patch }) => {
      const { data, error } = await apiClient.PATCH("/admin/users/{user_id}", {
        params: { path: { user_id: id } },
        body: partial(patch),
      });
      return data ?? fail(error, "USER_UPDATE_REFUSED");
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      // Un rôle changé change ce que l'interface propose : `GET /me` est périmé.
      void queryClient.invalidateQueries({ queryKey: ["me"] });
    },
  });
}

export function useAdminConfig() {
  return useQuery<ConfigView>({
    queryKey: ["admin", "config"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/admin/config", {});
      return data ?? fail(error, "ADMIN_CONFIG_UNAVAILABLE");
    },
  });
}

/**
 * Enregistrement du fragment par défaut (DATA-13).
 *
 * Le corps ne porte que `config` : les presets sont des fichiers livrés avec l'image
 * (CFG-05) et un corps qui tenterait de les redéfinir serait refusé.
 */
export function useSaveAdminConfig() {
  const queryClient = useQueryClient();
  return useMutation<ConfigView, Error, Record<string, unknown>>({
    mutationFn: async (config) => {
      const { data, error } = await apiClient.PUT("/admin/config", {
        body: { config: config as ConfigView["config"] },
      });
      return data ?? fail(error, "INVALID_CONFIG");
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "config"] });
    },
  });
}

export function useDashboard() {
  return useQuery<Dashboard>({
    queryKey: ["admin", "dashboard"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/admin/dashboard", {});
      return data ?? fail(error, "DASHBOARD_UNAVAILABLE");
    },
  });
}
