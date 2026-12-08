/**
 * Coquille de l'application (UI-01). Les écrans eux-mêmes arrivent avec les tickets
 * suivants : ici seulement l'en-tête, la connexion Google et la démonstration du
 * repère de contenu généré (UI-05).
 */

import { GeneratedBadge } from "@/components/GeneratedBadge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/auth/AuthProvider";
import { useT } from "@/i18n";

export function App() {
  const t = useT();
  const { user, loading, signInWithGoogle, signOutUser } = useAuth();

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="flex items-center justify-between gap-4 border-b border-border px-6 py-4">
        <div>
          <h1 className="text-lg font-semibold" dir="auto">
            {t("app.title")}
          </h1>
          <p className="text-sm text-muted-foreground" dir="auto">
            {t("app.tagline")}
          </p>
        </div>

        <div className="flex items-center gap-3">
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
        </div>
      </header>

      <main className="px-6 py-8">
        <GeneratedBadge />
      </main>
    </div>
  );
}
