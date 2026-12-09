/**
 * Navigation interne de l'administration (UI-01, UI-21).
 *
 * UI-21 réunit cinq volets, chacun avec son URL (UI-01). Sans ces onglets, quatre d'entre
 * eux ne s'atteignaient qu'en tapant leur adresse : la coquille ne porte qu'une entrée
 * `/admin`, et une entrée par volet dans la barre principale noierait la navigation du
 * reste de l'application sous des écrans qui ne concernent qu'un `admin`.
 *
 * Les liens ne sont pas gardés par le rôle : ce composant n'est monté que dans
 * l'administration, derrière la garde `atLeast(role, "admin")` des routes. Les répéter
 * ici donnerait une seconde règle à maintenir, qui finirait par dire autre chose.
 */

import { NavLink } from "react-router-dom";

import { useT } from "@/i18n";

export function AdminNav() {
  const t = useT();

  return (
    <nav
      data-admin-nav
      className="flex flex-wrap gap-3 border-b border-border px-4 py-2 text-sm"
    >
      <NavLink data-admin-nav-link="dashboard" to="/admin/dashboard" className="hover:underline">
        {t("admin.nav.dashboard")}
      </NavLink>
      <NavLink data-admin-nav-link="requests" to="/admin/requests" className="hover:underline">
        {t("admin.nav.requests")}
      </NavLink>
      <NavLink data-admin-nav-link="users" to="/admin/users" className="hover:underline">
        {t("admin.nav.users")}
      </NavLink>
      <NavLink data-admin-nav-link="config" to="/admin/config" className="hover:underline">
        {t("admin.nav.config")}
      </NavLink>
      <NavLink data-admin-nav-link="profiles" to="/admin/profiles" className="hover:underline">
        {t("admin.nav.profiles")}
      </NavLink>
    </nav>
  );
}
