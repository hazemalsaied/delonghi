// Exigence visée : UI-01 — chaque écran du §16.2 est atteignable. La barre de navigation
// de la coquille offre une entrée par écran livré, et ne propose à chaque rôle que ce que
// l'API lui accorderait (ROLE-05, ROLE-10) : l'administration à l'`admin`, les lots au
// `batch`, les profils de traduction à l'`oneshot`, le dépôt dès le `tester`.
//
// Le rôle vient de `GET /me` (ROLE-11), jamais d'un jeton décodé ici : le hook `useMe` est
// remplacé par un double, donc aucune requête n'est faite (QA-06). `@/routes` est bouchonné
// pour que ce test ne porte que sur la coquille — monter les routes chargerait toute la
// couche de données et `pdfjs-dist`, que jsdom ne sait pas rendre.
//
// Ce test n'est pas traçable par `scripts/trace.py` : la traçabilité de UI-01 pour la
// navigation est assurée par `tests/unit/web/test_navigation.py`.

import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "@/App";
import type { components } from "@/api/schema";
import { I18nProvider } from "@/i18n";

type Role = components["schemas"]["Role"];

/** Le rôle que `GET /me` renverra pour le rendu courant, ou aucun profil du tout. */
let role: Role | undefined;

vi.mock("@/api/ingestion", () => ({
  useMe: () => ({
    data: role === undefined ? undefined : { id: "user-1", role },
    isPending: false,
    isError: false,
  }),
  useSubmitIngestion: () => ({ mutate: vi.fn(), error: null }),
}));

vi.mock("@/routes", () => ({ AppRoutes: () => <div data-routes /> }));

vi.mock("@/auth/AuthProvider", () => ({
  useAuth: () => ({
    user: { email: "lecteur@example.test" },
    loading: false,
    signInWithGoogle: vi.fn(),
    signOutUser: vi.fn(),
  }),
}));

/** Les entrées de navigation attendues : marqueur, URL, et rôle minimal (§3.2). */
const ENTRIES: { name: string; url: string; from: Role | "public" }[] = [
  { name: "library", url: "/library", from: "public" },
  { name: "ingestion", url: "/ingestion", from: "tester" },
  { name: "translationProfiles", url: "/translation-profiles", from: "oneshot" },
  { name: "batches", url: "/batches", from: "batch" },
  { name: "admin", url: "/admin", from: "admin" },
];

function renderApp(as: Role | undefined) {
  role = as;
  return render(
    <MemoryRouter>
      <I18nProvider>
        <App />
      </I18nProvider>
    </MemoryRouter>,
  );
}

/** Les marqueurs des entrées affichées, dans l'ordre de la barre. */
function visibleEntries(container: HTMLElement): string[] {
  return [...container.querySelectorAll("[data-nav]")].map(
    (entry) => entry.getAttribute("data-nav") ?? "",
  );
}

function entry(container: HTMLElement, name: string): HTMLElement | null {
  return container.querySelector<HTMLElement>(`[data-nav="${name}"]`);
}

beforeEach(() => {
  role = undefined;
});

describe("App — barre de navigation (UI-01)", () => {
  it("offre la bibliothèque même sans profil connu", () => {
    // Un `viewer` n'a pas accès à `GET /me` : l'absence de profil ne doit pas faire
    // disparaître l'entrée publique de la bibliothèque.
    const { container } = renderApp(undefined);
    expect(visibleEntries(container)).toEqual(["library"]);
  });

  it("ne propose aucune entrée privée à un viewer", () => {
    const { container } = renderApp("viewer");
    expect(visibleEntries(container)).toEqual(["library"]);
  });

  it("propose le dépôt dès le rôle tester, et rien de plus", () => {
    const { container } = renderApp("tester");
    expect(visibleEntries(container)).toContain("ingestion");
    expect(visibleEntries(container)).not.toContain("translationProfiles");
    expect(visibleEntries(container)).not.toContain("batches");
    expect(visibleEntries(container)).not.toContain("admin");
  });

  it("propose les profils de traduction au rôle oneshot, sans les lots", () => {
    const { container } = renderApp("oneshot");
    expect(visibleEntries(container)).toContain("translationProfiles");
    expect(visibleEntries(container)).toContain("ingestion");
    expect(visibleEntries(container)).not.toContain("batches");
    expect(visibleEntries(container)).not.toContain("admin");
  });

  it("propose les lots au rôle batch, sans l'administration", () => {
    const { container } = renderApp("batch");
    expect(visibleEntries(container)).toContain("batches");
    expect(visibleEntries(container)).not.toContain("admin");
  });

  it("propose toutes les entrées, dont l'administration, au rôle admin", () => {
    const { container } = renderApp("admin");
    const visible = visibleEntries(container);
    for (const expected of ENTRIES) {
      expect(visible, `entrée manquante : ${expected.name}`).toContain(expected.name);
    }
  });

  it.each(ENTRIES)("l'entrée $name mène à $url", ({ name, url }) => {
    const { container } = renderApp("admin");
    const link = entry(container, name);
    expect(link, `entrée manquante : ${name}`).not.toBeNull();
    const anchor = link?.tagName === "A" ? link : link?.querySelector("a");
    expect(anchor?.getAttribute("href")).toBe(url);
  });

  it("n'affiche aucun libellé de navigation en clé brute", () => {
    const { container } = renderApp("admin");
    for (const expected of ENTRIES) {
      const label = entry(container, expected.name)?.textContent?.trim() ?? "";
      expect(label, `libellé vide : ${expected.name}`).not.toBe("");
      expect(label, `clé i18n brute affichée : ${label}`).not.toMatch(/^app\.nav\./);
    }
  });
});
