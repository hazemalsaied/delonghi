/**
 * Utilisateurs, rôles et quotas (UI-21, ROLE-05, ROLE-10, ROLE-14).
 *
 * **Le `PATCH` ne porte que ce qui a changé.** La route applique
 * `model_dump(exclude_unset=True)` : un corps qui porterait tous les champs écraserait
 * les quotas d'un utilisateur dont on ne change que le rôle, et remettrait `disabled` à
 * la valeur affichée — périmée si un autre `admin` vient de le désactiver. Chaque action
 * de cet écran envoie donc une seule clé.
 *
 * **Un `admin` ne se retire pas son propre rôle.** Rien côté serveur ne l'en empêche et
 * aucune route ne permet de se le redonner : le dernier administrateur se verrouillerait
 * hors de l'administration, pour lui et pour tout le monde. Sa propre ligne n'offre donc
 * ni changement de rôle ni désactivation.
 *
 * **Un quota vidé n'est pas un quota à zéro.** `Quotas` documente `None` comme « aucune
 * limite » : un champ vidé puis envoyé à `0` — ce que `Number("")` produit — bloquerait
 * l'utilisateur au lieu de le libérer. Un champ vide envoie donc `null`.
 *
 * Les trois quotas partent ensemble, parce que `Quotas` est un objet entier côté API :
 * n'envoyer que le champ touché remettrait les deux autres à leur défaut.
 */

import { useState } from "react";

import type { components } from "@/api/schema";
import { Text } from "@/components/Text";
import { Button } from "@/components/ui/button";
import { useT } from "@/i18n";

type User = components["schemas"]["User"];
type UserUpdate = components["schemas"]["UserUpdate"];
type Role = components["schemas"]["Role"];
type Quotas = components["schemas"]["Quotas"];

type UsersProps = {
  users: User[];
  /** L'`admin` connecté, pour qu'il ne se dégrade pas lui-même. */
  currentUserId: string;
  onUpdate: (id: string, patch: UserUpdate) => void;
};

/** Les trois quotas de ROLE-14, dans l'ordre où l'API les déclare. */
const QUOTA_FIELDS = ["pages_per_month", "cost_per_month_usd", "pending_requests"] as const;

type QuotaField = (typeof QUOTA_FIELDS)[number];

/**
 * Le pas de chaque quota, tel que le schéma le déclare.
 *
 * `pages_per_month` et `pending_requests` sont des entiers : proposer `2,5 page` ou
 * `-3 demandes` ferait refuser l'enregistrement par l'API (422) après le clic, ce que le
 * champ peut interdire avant.
 */
const QUOTA_STEP: Record<QuotaField, number> = {
  "pages_per_month": 1,
  "cost_per_month_usd": 0.01,
  "pending_requests": 1,
};

/** Le texte d'un champ : vide pour « aucune limite » (`null`), jamais « 0 ». */
function shown(value: number | null | undefined): string {
  return value === null || value === undefined ? "" : String(value);
}

/** `null` pour un champ vide — « aucune limite » —, jamais `0` (`Number("")`). */
function parsed(text: string): number | null {
  const trimmed = text.trim();
  if (trimmed === "") {
    return null;
  }
  const value = Number(trimmed);
  return Number.isFinite(value) ? value : null;
}

export function Users({ users, currentUserId, onUpdate }: UsersProps) {
  const t = useT();
  const [drafts, setDrafts] = useState<Record<string, Quotas>>({});

  // Clés citées et écrites en clair : la garde d'UI-04 lit les appels littéraux à
  // `t("…")`, et un test statique exige un libellé par valeur de `Role` (§3.2).
  const roleLabels: Record<Role, string> = {
    "viewer": t("admin.users.roles.viewer"),
    "tester": t("admin.users.roles.tester"),
    "oneshot": t("admin.users.roles.oneshot"),
    "batch": t("admin.users.roles.batch"),
    "admin": t("admin.users.roles.admin"),
  };
  // L'ordre cumulatif de ROLE-10, du moins au plus étendu.
  const roles: Role[] = ["viewer", "tester", "oneshot", "batch", "admin"];

  const quotasOf = (user: User): Quotas => drafts[user.id] ?? user.quotas ?? {};

  const editQuota = (user: User, field: QuotaField, text: string) => {
    setDrafts({ ...drafts, [user.id]: { ...quotasOf(user), [field]: parsed(text) } });
  };

  const quotaLabels: Record<QuotaField, string> = {
    "pages_per_month": t("admin.users.quotas.pages"),
    "cost_per_month_usd": t("admin.users.quotas.cost"),
    "pending_requests": t("admin.users.quotas.pending"),
  };

  return (
    <section className="space-y-4 p-4">
      <Text as="h1" className="text-lg font-semibold">
        {t("admin.users.title")}
      </Text>

      <ul className="space-y-3">
        {users.map((user) => {
          const self = user.id === currentUserId;
          const role = user.role ?? "viewer";
          const quotas = quotasOf(user);
          const disabled = user.disabled === true;
          return (
            <li
              key={user.id}
              data-user={user.id}
              className="space-y-2 rounded-md border border-border p-3"
            >
              <div className="flex flex-wrap items-center gap-3 text-sm">
                {/* Le nom affiché peut être en arabe ou mixte (NFR-ML-04). */}
                <span data-user-name className="font-medium">
                  <Text as="span">{user.display_name}</Text>
                </span>
                <span data-user-email className="text-xs text-muted-foreground">
                  {user.email}
                </span>
                <span data-user-role className="text-xs">
                  {roleLabels[role]}
                </span>
              </div>

              <label className="flex flex-wrap items-center gap-2 text-xs">
                <span className="text-muted-foreground">{t("admin.users.role")}</span>
                <select
                  data-user-role-select={user.id}
                  value={role}
                  onChange={(event) => {
                    const chosen = event.target.value as Role;
                    // `disabled` n'est qu'un indice visuel : la règle est ici. Rien à
                    // écrire non plus quand le rôle choisi est celui qu'il a déjà — le
                    // `PATCH` serait un appel sans effet, suivi d'un rechargement.
                    if (!self && chosen !== role) {
                      onUpdate(user.id, { role: chosen });
                    }
                  }}
                  disabled={self}
                  className="rounded-md border border-border bg-background px-2 py-1"
                >
                  {roles.map((value) => (
                    <option key={value} value={value}>
                      {roleLabels[value]}
                    </option>
                  ))}
                </select>
                {self ? (
                  <span data-user-self className="text-muted-foreground">
                    {t("admin.users.selfLocked")}
                  </span>
                ) : null}
              </label>

              <label className="flex items-center gap-2 text-xs">
                <input
                  data-user-disabled={user.id}
                  type="checkbox"
                  checked={disabled}
                  onChange={() => {
                    // Même raison : la règle n'est pas dans l'attribut `disabled`.
                    if (!self) {
                      onUpdate(user.id, { disabled: !disabled });
                    }
                  }}
                  disabled={self}
                />
                <span className="text-muted-foreground">{t("admin.users.disabled")}</span>
              </label>

              <div className="flex flex-wrap items-end gap-3 text-xs">
                {QUOTA_FIELDS.map((field) => (
                  <label key={field} className="flex flex-col gap-1">
                    <span className="text-muted-foreground">{quotaLabels[field]}</span>
                    <input
                      data-user-quota={field}
                      type="number"
                      // Les trois quotas sont `minimum: 0` dans `Quotas` : une valeur
                      // négative serait refusée (422).
                      min={0}
                      step={QUOTA_STEP[field]}
                      value={shown(quotas[field])}
                      onChange={(event) => editQuota(user, field, event.target.value)}
                      className="w-32 rounded-md border border-border bg-background px-2 py-1"
                    />
                  </label>
                ))}
                <Button
                  data-user-save-quotas={user.id}
                  variant="outline"
                  // Les trois champs partent ensemble : `Quotas` est un objet entier.
                  onClick={() => onUpdate(user.id, { quotas })}
                >
                  {t("admin.users.saveQuotas")}
                </Button>
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
