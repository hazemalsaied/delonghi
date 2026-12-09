/**
 * Coquille de l'application (UI-01) : en-tête, navigation, connexion Google et routage.
 *
 * **Une entrée par écran livré.** UI-01 n'exige qu'une URL propre, mais un écran qui ne
 * s'atteint qu'en tapant son adresse n'est utilisable par personne — et c'était la
 * justification même de l'écran des lots (SEQ-13). Les profils de traduction, le dépôt,
 * les lots et l'administration n'avaient aucun lien ; les voici.
 *
 * **Une entrée n'est offerte qu'au rôle qui peut s'en servir**, par `atLeast` : les rôles
 * sont cumulatifs (ROLE-10), et le minimum de chaque entrée est celui qu'exige la route
 * derrière l'écran. Une entrée non autorisée n'est pas rendue, plutôt que grisée : un
 * `viewer` n'a pas à deviner ce qu'il manque, et c'est ce que font déjà les actions
 * conditionnées au rôle (T-059) et la garde de l'administration.
 *
 * Le rôle vient de `GET /me` (API-02), jamais d'un jeton décodé ici : le front ne lit pas
 * les revendications d'un jeton, dont il n'a pas à connaître la forme.
 */

import { Link } from "react-router-dom";

import { useMe } from "@/api/ingestion";
import { useAuth } from "@/auth/AuthProvider";
import { Button } from "@/components/ui/button";
import { useT } from "@/i18n";
import { atLeast } from "@/lib/roles";
import { AppRoutes } from "@/routes";

export function App() {
  const t = useT();
  const { user, loading, signInWithGoogle, signOutUser } = useAuth();
  const me = useMe();
  const role = me.data?.role;

  return (
    <div className="flex min-h-screen flex-col bg-background text-foreground">
      <header className="flex items-center justify-between gap-4 border-b border-border px-6 py-4">
        <div>
          <h1 className="text-lg font-semibold" dir="auto">
            {t("app.title")}
          </h1>
          <p className="text-sm text-muted-foreground" dir="auto">
            {t("app.tagline")}
          </p>
        </div>

        <nav className="flex flex-wrap items-center gap-3">
          {/* La bibliothèque est offerte à tout le monde : un `viewer` y voit les
              documents de démonstration (NFR-30). */}
          <Link data-nav="library" to="/library" className="text-sm hover:underline">
            {t("app.nav.library")}
          </Link>
          {/* `POST /requests` exige `tester` : c'est l'écriture la plus basse qu'offre
              l'écran de dépôt (UI-19, NFR-32). */}
          {atLeast(role, "tester") ? (
            <Link data-nav="ingestion" to="/ingestion" className="text-sm hover:underline">
              {t("app.nav.ingestion")}
            </Link>
          ) : null}
          {/* `GET /translation-profiles` exige `oneshot`. */}
          {atLeast(role, "oneshot") ? (
            <Link
              data-nav="translationProfiles"
              to="/translation-profiles"
              className="text-sm hover:underline"
            >
              {t("app.nav.translationProfiles")}
            </Link>
          ) : null}
          {/* `GET /batches` exige `batch` (SEQ-13). */}
          {atLeast(role, "batch") ? (
            <Link data-nav="batches" to="/batches" className="text-sm hover:underline">
              {t("app.nav.batches")}
            </Link>
          ) : null}
          {/* Les cinq volets d'UI-21 sont réservés à l'`admin` ; leurs onglets vivent
              dans l'administration elle-même (`pages/admin/AdminNav.tsx`). */}
          {atLeast(role, "admin") ? (
            <Link data-nav="admin" to="/admin" className="text-sm hover:underline">
              {t("app.nav.admin")}
            </Link>
          ) : null}
          <span className="text-sm text-muted-foreground" dir="auto">
            {loading ? t("auth.loading") : (user?.email ?? t("auth.anonymous"))}
          </span>
          {user === null ? (
            <Button onClick={() => void signInWithGoogle()} disabled={loading}>
              {t("auth.signIn")}
            </Button>
          ) : (
            <Button variant="outline" onClick={() => void signOutUser()}>
              {t("auth.signOut")}
            </Button>
          )}
        </nav>
      </header>

      <main className="min-h-0 flex-1">
        <AppRoutes />
      </main>
    </div>
  );
}
