// Exigence visée : UI-11 — bibliothèque : grille des couvertures, filtres par langue,
// statut, auteur, thème et niveau de droits. Libellés en français par l'i18n (UI-04).
// Les documents sont reçus **en props** : la page ne fait aucune requête ici, ce qui
// rend ce test possible sans réseau (QA-06) et prépare les écrans `viewer` alimentés
// par des JSON statiques (UI-03, NFR-03).
// Ce test n'est pas traçable par `scripts/trace.py` : la traçabilité de UI-11 est
// assurée par `tests/unit/web/test_reader.py`.

import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import type { components } from "@/api/schema";
import { I18nProvider } from "@/i18n";
import { Library } from "@/pages/Library";

type Book = components["schemas"]["Book"];

const EXTRACTED = { source: "page:1", updated_at: "2026-01-01T00:00:00Z" } as const;
const GENERATED = {
  source: "generated",
  generated_by: { provider: "vertex", model: "deepseek-v4.1-flash", prompt_version: "1.0.0" },
} as const;

/** Un champ de métadonnée explicite, avec sa provenance (GEN-14). */
function field(value: unknown) {
  return { value, ...EXTRACTED };
}

// Un `Book` minimal : seuls les champs lus par la bibliothèque varient d'un document à
// l'autre. Un seul transtypage, à la construction, plutôt qu'un objet complet par cas.
function makeBook(overrides: Record<string, unknown>): Book {
  return {
    schema_version: "1.0.0",
    slug: "un-livre-0a1b2c3d",
    sha256: "0".repeat(64),
    original_filename: "un-livre.pdf",
    owner_id: "user-1",
    is_demo: false,
    rights_level: "public_domain",
    current_version: 1,
    state: "completed",
    languages: ["fra"],
    main_language: "fra",
    page_count: 120,
    cover: {
      uri: "runs/un-livre-0a1b2c3d/v1/02_cover/cover.png",
      thumb_uri: "runs/un-livre-0a1b2c3d/v1/02_cover/thumb.png",
      source: "extracted",
    },
    metadata_explicit: {
      title: field("Un livre"),
      authors: field(["Ibn Khaldoun"]),
    },
    metadata_implicit: { themes: [{ name: "histoire", ...GENERATED }] },
    toc: [],
    page_offsets: [],
    summaries: [],
    translations: [],
    chunk_count: 0,
    ...overrides,
  } as unknown as Book;
}

const MUQADDIMA = makeBook({
  slug: "muqaddima-0a1b2c3d",
  main_language: "ara",
  languages: ["ara"],
  state: "completed",
  rights_level: "public_domain",
  cover: {
    uri: "runs/muqaddima-0a1b2c3d/v1/02_cover/cover.png",
    thumb_uri: "runs/muqaddima-0a1b2c3d/v1/02_cover/thumb.png",
    source: "extracted",
  },
  metadata_explicit: {
    title: field("المقدمة"),
    authors: field(["Ibn Khaldoun"]),
  },
  metadata_implicit: { themes: [{ name: "histoire", ...GENERATED }] },
});

const LEVIATHAN = makeBook({
  slug: "leviathan-1b2c3d4e",
  main_language: "eng",
  languages: ["eng"],
  state: "awaiting_validation",
  rights_level: "copyrighted",
  cover: {
    uri: "runs/leviathan-1b2c3d4e/v1/02_cover/cover.png",
    thumb_uri: "runs/leviathan-1b2c3d4e/v1/02_cover/thumb.png",
    source: "extracted",
  },
  metadata_explicit: {
    title: field("Leviathan"),
    authors: field(["Thomas Hobbes"]),
  },
  metadata_implicit: { themes: [{ name: "philosophie", ...GENERATED }] },
});

const BOOKS = [MUQADDIMA, LEVIATHAN];

function renderLibrary(books: Book[] = BOOKS) {
  // Un `MemoryRouter` suffit : les cartes mènent au lecteur par un lien de route, et
  // un `<Link>` hors routeur ne peut pas se rendre.
  return render(
    <MemoryRouter>
      <I18nProvider>
        <Library books={books} />
      </I18nProvider>
    </MemoryRouter>,
  );
}

/** Les slugs des cartes affichées, dans l'ordre de la grille. */
function visibleSlugs(container: HTMLElement): string[] {
  return [...container.querySelectorAll("[data-book]")].map(
    (card) => card.getAttribute("data-book") ?? "",
  );
}

function setFilter(container: HTMLElement, name: string, value: string): void {
  const control = container.querySelector(`[data-filter="${name}"]`);
  expect(control, `missing filter control: ${name}`).not.toBeNull();
  fireEvent.change(control as HTMLSelectElement, { target: { value } });
}

describe("Library", () => {
  it("rend une carte par document, avec sa vignette de couverture", () => {
    const { container } = renderLibrary();
    expect(visibleSlugs(container)).toEqual([MUQADDIMA.slug, LEVIATHAN.slug]);

    const thumbs = container.querySelectorAll("img");
    expect(thumbs.length).toBe(2);
    expect([...thumbs].map((img) => img.getAttribute("src"))).toContain(
      MUQADDIMA.cover?.thumb_uri,
    );
  });

  it("filtre par langue", () => {
    const { container } = renderLibrary();
    setFilter(container, "language", "ara");
    expect(visibleSlugs(container)).toEqual([MUQADDIMA.slug]);
  });

  it("filtre par statut", () => {
    const { container } = renderLibrary();
    setFilter(container, "state", "awaiting_validation");
    expect(visibleSlugs(container)).toEqual([LEVIATHAN.slug]);
  });

  it("filtre par auteur", () => {
    const { container } = renderLibrary();
    setFilter(container, "author", "Thomas Hobbes");
    expect(visibleSlugs(container)).toEqual([LEVIATHAN.slug]);
  });

  it("filtre par thème", () => {
    const { container } = renderLibrary();
    setFilter(container, "theme", "histoire");
    expect(visibleSlugs(container)).toEqual([MUQADDIMA.slug]);
  });

  it("filtre par niveau de droits", () => {
    const { container } = renderLibrary();
    setFilter(container, "rights", "public_domain");
    expect(visibleSlugs(container)).toEqual([MUQADDIMA.slug]);
  });

  it("cumule deux filtres", () => {
    // Deux filtres se combinent : un critère ne remplace pas l'autre.
    const { container } = renderLibrary();
    setFilter(container, "language", "ara");
    setFilter(container, "rights", "copyrighted");
    expect(visibleSlugs(container)).toEqual([]);
  });

  it("affiche un message traduit quand aucun document ne correspond", () => {
    const { container } = renderLibrary([]);
    expect(visibleSlugs(container)).toEqual([]);
    const empty = container.querySelector("[data-empty]");
    expect(empty).not.toBeNull();
    // Le message est traduit, pas une clé d'i18n brute affichée telle quelle.
    expect(empty?.textContent?.trim()).not.toBe("");
    expect(empty?.textContent ?? "").not.toMatch(/^[a-z]+(\.[a-zA-Z]+)+$/);
  });

  it("mène au lecteur du document", () => {
    const { container } = renderLibrary();
    const card = container.querySelector(`[data-book="${MUQADDIMA.slug}"]`);
    const link = card?.querySelector("a") ?? card?.closest("a");
    expect(link?.getAttribute("href")).toContain(`/books/${MUQADDIMA.slug}`);
  });

  // UI-01 — la grille ne menait qu'au lecteur : la fiche du document, et donc la
  // couverture et les traductions qui n'ont de lien que depuis elle, n'était atteignable
  // par aucun clic.
  it("mène à la fiche du document, par un lien distinct de celui du lecteur", () => {
    const { container } = renderLibrary();
    const card = container.querySelector(`[data-book="${MUQADDIMA.slug}"]`);
    expect(card, "carte manquante").not.toBeNull();

    const reader = card?.querySelector("[data-book-reader]");
    const sheet = card?.querySelector("[data-book-sheet]");
    expect(reader, "lien vers le lecteur manquant").not.toBeNull();
    expect(sheet, "lien vers la fiche manquant").not.toBeNull();

    const href = (element: Element | null | undefined) =>
      element?.tagName === "A"
        ? element.getAttribute("href")
        : (element?.querySelector("a")?.getAttribute("href") ?? null);

    // Les deux liens ne se confondent pas : la fiche vit sous `/document`, et le lecteur
    // est le `slug` seul. Une comparaison exacte, donc : `toContain` passerait pour les
    // deux, puisque l'URL du lecteur est un préfixe de celle de la fiche.
    expect(href(reader)).toBe(`/books/${MUQADDIMA.slug}`);
    expect(href(sheet)).toBe(`/books/${MUQADDIMA.slug}/document`);
  });

  it("donne à chaque document de la grille ses deux liens", () => {
    const { container } = renderLibrary();
    for (const book of BOOKS) {
      const card = container.querySelector(`[data-book="${book.slug}"]`);
      expect(card?.querySelector("[data-book-reader]"), book.slug).not.toBeNull();
      expect(card?.querySelector("[data-book-sheet]"), book.slug).not.toBeNull();
    }
  });

  it("n'affiche aucun libellé de filtre en clé brute", () => {
    renderLibrary();
    expect(screen.queryByText(/^library\./)).toBeNull();
  });
});
