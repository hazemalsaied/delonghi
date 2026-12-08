/**
 * Comparaison des rôles (ROLE-10), en un seul endroit.
 *
 * « Les rôles DOIVENT être cumulatifs dans l'ordre `viewer < tester < oneshot < batch <
 * admin` » : la question posée par l'interface n'est donc jamais « quel rôle ? » mais
 * « au moins ce rôle ? ». Une comparaison écrite en dur — `role === "batch" || role ===
 * "admin"` — dit la même chose aujourd'hui et casse au premier rôle ajouté entre les
 * deux.
 */

import type { components } from "@/api/schema";

type Role = components["schemas"]["Role"];

/** Les rôles dans l'ordre cumulatif de ROLE-10. */
export const ROLE_ORDER: Role[] = ["viewer", "tester", "oneshot", "batch", "admin"];

export function atLeast(role: Role | undefined, required: Role): boolean {
  if (role === undefined) {
    return false;
  }
  return ROLE_ORDER.indexOf(role) >= ROLE_ORDER.indexOf(required);
}
