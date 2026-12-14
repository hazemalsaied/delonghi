// Exigences visées : UI-01 (le lien de l'accueil mène à une route réellement montée,
// plus aucun lien mort), UI-03 et NFR-03 (le lecteur de démonstration lit ses artefacts
// par la couche de données de `@/demo/reader`, jamais par le client généré), UI-12 (même
// écran que le lecteur authentifié) et T-064 : un artefact absent (document
// partiellement publié) ne fait pas échouer l'écran.
//
// La couche de données est entièrement remplacée par des doubles (QA-06) : aucune
// requête. Ce test n'est pas traçable par `scripts/trace.py` (il ne lit que les
// docstrings Python) ; la traçabilité passe par `tests/unit/web/test_demo_reader.py`.

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { I18nProvider } from "@/i18n";
import { AppRoutes } from "@/routes";

// `routes.tsx` initialise le SDK Firebase au chargement et monte le lecteur, qui charge
// `pdfjs-dist` : jsdom n'a ni canvas ni `DOMMatrix`. Aucun des deux n'a de rapport avec
// ce test, d'où les bouchons — même convention que `Jobs.test.tsx`.
vi.mock("pdfjs-dist", () => ({
  GlobalWorkerOptions: { workerSrc: "" },
  getDocument: () => ({ promise: Promise.resolve({ numPages: 1 }) }),
}));

vi.mock("@/auth/firebase", () => ({
  firebaseApp: { name: "fake-app" },
  firebaseAuth: { currentUser: null },
}));

const SLUG = "tour-du-monde-0a1b2c3d";

const BOOK = {
  slug: SLUG,
  original_filename: "tour-du-monde.pdf",
  owner_id: "demo",
  current_version: 1,
  is_demo: true,
  rights_level: "public_domain",
  state: "completed",
  page_count: 42,
};

const stub = vi.hoisted(() => ({
  book: undefined as Record<string, unknown> | undefined,
  pdfUrl: undefined as string | undefined,
  pages: [] as unknown[],
  chunks: [] as unknown[],
}));

// Remplace entièrement le chargeur de démonstration (`@/demo/reader`) : ce test porte
// sur l'écran et sa route, pas sur le chargement des fichiers statiques, déjà couvert
// par `reader.test.ts`.
vi.mock("@/demo/reader", () => ({
  loadDemoBook: async () => stub.book,
  loadDemoReaderArtifacts: async () => ({
    pdfUrl: stub.pdfUrl,
    pages: stub.pages,
    chunks: stub.chunks,
    urlFor: () => undefined,
  }),
}));

function renderDemo() {
  // `DemoReaderRoute` appelle `useQuery` directement, comme `HomeRoute` (toutes deux
  // alimentées par la démonstration statique) : il leur faut un vrai `QueryClient`, que
  // les écrans authentifiés n'exigent pas ici puisque leurs tests remplacent leurs
  // propres hooks de données entièrement.
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[`/demo/books/${SLUG}`]}>
        <I18nProvider>
          <AppRoutes />
        </I18nProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("DemoReaderRoute — lien de l'accueil (UI-01, T-064)", () => {
  it("monte le lecteur sur /demo/books/:slug, l'adresse que l'accueil porte par document", async () => {
    stub.book = { ...BOOK };
    stub.pdfUrl = `/demo/files/runs/${SLUG}/source.pdf`;
    stub.pages = [];
    stub.chunks = [];

    const { container } = renderDemo();

    await waitFor(() =>
      expect(
        container.querySelector("[data-pdf-page]"),
        "the demo reader route must mount the reader, not a dead link",
      ).not.toBeNull(),
    );
  });
});

describe("DemoReaderRoute — artefact absent (UI-03, NFR-03)", () => {
  it("reste lisible quand les pages et les chunks n'ont pas été exportés", async () => {
    stub.book = { ...BOOK };
    stub.pdfUrl = `/demo/files/runs/${SLUG}/source.pdf`;
    stub.pages = [];
    stub.chunks = [];

    const { container } = renderDemo();

    // Le lecteur reste monté (le PDF est là) ; l'extraction et les chunks vides n'y
    // changent rien — pas d'écran d'échec générique.
    await waitFor(() => expect(container.querySelector("[data-pdf-page]")).not.toBeNull());
  });

  it("affiche l'absence de PDF comme reader.noSource, pas un échec générique", async () => {
    stub.book = { ...BOOK };
    stub.pdfUrl = undefined;
    stub.pages = [];
    stub.chunks = [];

    const { container } = renderDemo();

    await waitFor(() => expect(container.textContent).toContain("introuvable"));
    expect(container.querySelector("[data-pdf-page]")).toBeNull();
    expect(container.textContent?.toLowerCase()).not.toContain("le chargement a échoué");
  });

  it("ne lève pas pour un document inconnu : un message, jamais un écran cassé", async () => {
    stub.book = undefined;

    const { container } = renderDemo();

    await waitFor(() => expect(container.textContent).toContain("échoué"));
  });
});
