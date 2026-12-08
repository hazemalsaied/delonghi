/**
 * Coquille de l'application (UI-01) : en-tête, connexion Google et routage des écrans
 * (bibliothèque et lecteur, UI-11 et UI-12).
 */

import { Link } from "react-router-dom";

import { useAuth } from "@/auth/AuthProvider";
import { Button } from "@/components/ui/button";
import { useT } from "@/i18n";
import { AppRoutes } from "@/routes";

export function App() {
  const t = useT();
  const { user, loading, signInWithGoogle, signOutUser } = useAuth();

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

        <nav className="flex items-center gap-3">
          <Link to="/library" className="text-sm hover:underline">
            {t("app.library")}
          </Link>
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
