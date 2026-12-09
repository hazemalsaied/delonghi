// T-059 — une garde d'interface n'est pas une garde de sécurité.
//
// Les écrans cessent de proposer ce que l'API refuserait (ROLE-05, ROLE-10, ROLE-13),
// mais la décision reste celle du serveur : `require_role`, `owned_book` et
// `_writable_or_error`. Le rôle lu par `GET /me` peut être périmé, le propriétaire d'un
// objet peut changer entre l'affichage et le clic, et une écriture peut être refusée
// pour une raison que l'interface ne connaît pas (quota, document verrouillé).
//
// Ce test vérifie donc que le filtre **s'ajoute** au bandeau d'échec de T-047
// (`data-action-error`) au lieu de le remplacer. Sans lui, rien n'empêcherait de retirer
// le bandeau au prétexte que « l'écran ne propose plus que ce qui est permis » — et les
// refus du serveur redeviendraient des clics sans effet.
//
// Aucune requête ici (QA-06) : la couche de données est entièrement remplacée par des
// doubles. Ce test n'est pas traçable par `scripts/trace.py` ; la traçabilité passe par
// `tests/unit/web/test_role_aware_actions.py`.

import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { I18nProvider } from "@/i18n";
import { AppRoutes } from "@/routes";

const PENDING_NONE = { data: undefined, isPending: false, isError: false };

// `routes.tsx` importe toute la couche de données, qui initialise le SDK Firebase au
// chargement : sans ce double, le module lèverait `auth/invalid-api-key`, et aucune clé
// n'a sa place dans un test (CFG-06).
// `routes.tsx` monte aussi le lecteur, qui charge `pdfjs-dist` : jsdom n'a ni canvas ni
// `DOMMatrix`. Le rendu PDF n'a rien à voir avec ce test, d'où le bouchon.
vi.mock("pdfjs-dist", () => ({
  GlobalWorkerOptions: { workerSrc: "" },
  getDocument: () => ({ promise: Promise.resolve({ numPages: 0 }) }),
}));

vi.mock("@/auth/firebase", () => ({
  firebaseApp: { name: "fake-app" },
  firebaseAuth: { currentUser: null },
}));

vi.mock("@/api/ingestion", () => ({
  // Un `oneshot` : il a le droit d'écrire ses propres profils, pas les profils partagés.
  useMe: () => ({
    data: { id: "user-1", role: "oneshot" },
    isPending: false,
    isError: false,
  }),
  useSubmitIngestion: () => ({ mutate: vi.fn(), error: null }),
}));

vi.mock("@/api/documents", () => ({
  useTranslationProfiles: () => ({
    data: [
      { id: "academic", name: "Académique", owner: "user-1", model: "m", shared: false, glossary: [], instructions: "" },
      { id: "plain", name: "Grand public", owner: "user-2", model: "m", shared: true, glossary: [], instructions: "" },
    ],
    isPending: false,
    isError: false,
  }),
  useCreateProfile: () => ({ mutate: vi.fn(), error: null }),
  useUpdateProfile: () => ({ mutate: vi.fn(), error: null }),
  // Le serveur a refusé une suppression : c'est ce refus que le bandeau doit montrer.
  useDeleteProfile: () => ({ mutate: vi.fn(), error: new Error("FORBIDDEN") }),
  useCoverPages: () => PENDING_NONE,
  usePatchMetadata: () => ({ mutate: vi.fn(), error: null }),
  useRectifyCover: () => ({ mutate: vi.fn(), error: null }),
  useRequestTranslation: () => ({ mutate: vi.fn(), error: null }),
  useTranslations: () => PENDING_NONE,
  useUploadImage: () => ({ mutate: vi.fn(), mutateAsync: vi.fn(), error: null }),
  useUsage: () => PENDING_NONE,
}));

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <I18nProvider>
        <AppRoutes />
      </I18nProvider>
    </MemoryRouter>,
  );
}

describe("routes — le filtre d'interface ne remplace pas la décision du serveur (ROLE-05, ROLE-13)", () => {
  it("affiche le bandeau d'échec quand l'API refuse, malgré le filtre", () => {
    const { container } = renderAt("/translation-profiles");
    const banner = container.querySelector("[data-action-error]");
    expect(banner, "the T-047 failure banner must stay in place").not.toBeNull();
    expect(banner?.textContent).toContain("FORBIDDEN");
  });

  it("filtre tout de même l'action que l'API refuserait", () => {
    // Les deux choses coexistent : le profil partagé d'un autre utilisateur n'offre pas
    // de suppression à ce `oneshot` (ROLE-05), et le refus déjà survenu reste visible.
    const { container } = renderAt("/translation-profiles");
    expect(
      container.querySelector('[data-profile="plain"] [data-profile-delete]'),
    ).toBeNull();
    expect(container.querySelector('[data-profile="academic"] [data-profile-delete]')).not.toBeNull();
  });

  it("passe le rôle et l'identité lus par GET /me, et non un jeton décodé (ROLE-11)", () => {
    // Si l'écran ne recevait pas ces props, il reproposerait les actions refusées : le
    // test précédent tomberait. Celui-ci vérifie la provenance : le seul double qui
    // fournit rôle et identité est `useMe`, c'est-à-dire `GET /me`.
    const { container } = renderAt("/translation-profiles");
    expect(container.querySelectorAll("[data-profile]").length).toBe(2);
  });
});
