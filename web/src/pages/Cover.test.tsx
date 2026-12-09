// Exigence visée : UI-15 — écran de couverture : galerie des vignettes de P1
// (`01_preanalysis/pages.json`, champ `thumbnail` de chaque page, servi par URL
// signée), sélection d'une autre page, recadrage, téléversement et récupération par
// ISBN. Accessible pour chaque document, y compris issu d'un batch (P2-07).
// Les quatre rectifications sont le même appel, `POST /books/{slug}/cover`, distingué
// par `CoverRectification.operation` ∈ `select_page | crop | upload | isbn`. L'écran ne
// parle pas à l'API : il remonte la rectification par `onRectify`, et obtient l'URL
// signée d'un téléversement par `onUpload` (`POST /uploads`). Aucune requête ici
// (QA-06).
// Ce test n'est pas traçable par `scripts/trace.py` : la traçabilité de UI-15 est
// assurée par `tests/unit/web/test_document_screens.py`.

import { fireEvent, render, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { components as artifacts } from "@/api/artifacts";
import type { components } from "@/api/schema";
import { I18nProvider } from "@/i18n";
import { Cover } from "@/pages/Cover";

type BookModel = components["schemas"]["Book"];
type CoverRectification = components["schemas"]["CoverRectification"];
type AnalyzedPage = artifacts["schemas"]["AnalyzedPage"];
type Role = components["schemas"]["Role"];

const SLUG = "muqaddima-0a1b2c3d";

function page(index: number, label: string): AnalyzedPage {
  return {
    index,
    position: "head",
    source: "text_layer",
    text: "",
    word_count: 12,
    full_page_image: false,
    numbered_line_ratio: 0,
    keywords: [],
    classified_by: "light",
    classes: [{ label, confidence: 0.9, justification: "…" }],
    thumbnail: `runs/${SLUG}/v1/01_preanalysis/thumbs/p${index}.png`,
  } as unknown as AnalyzedPage;
}

const PAGES = [page(1, "cover"), page(2, "blank"), page(3, "title")];

const BOOK = {
  schema_version: "1.0.0",
  slug: SLUG,
  sha256: "0".repeat(64),
  original_filename: "muqaddima.pdf",
  owner_id: "user-1",
  is_demo: false,
  rights_level: "public_domain",
  current_version: 1,
  state: "awaiting_validation",
  main_language: "ara",
  languages: ["ara"],
  page_count: 560,
  cover: {
    uri: `runs/${SLUG}/v1/02_cover/cover.png`,
    thumb_uri: `runs/${SLUG}/v1/02_cover/thumb.png`,
    source: "extracted",
    source_page: 1,
  },
  metadata_explicit: { title: { value: "المقدمة", source: "page:1", updated_at: "2026-01-01T00:00:00Z" } },
  metadata_implicit: {},
  toc: [],
  page_offsets: [],
  summaries: [],
  translations: [],
  chunk_count: 0,
} as unknown as BookModel;

/** Les artefacts sont adressés par URL signée (NFR-20) : ici, une URL factice. */
function urlFor(path: string): string | undefined {
  return `https://signed.example/${path}?sig=x`;
}

// Le rôle et l'identité de l'appelant viennent de `GET /me` (ROLE-11) et sont posés en
// props par `routes.tsx`. Par défaut ici : un `admin` propriétaire du document ; les
// restrictions sont vérifiées en passant un autre appelant.
function renderCover(
  book: BookModel = BOOK,
  pages: AnalyzedPage[] = PAGES,
  caller: { role?: Role; currentUserId?: string } = {},
) {
  const onRectify = vi.fn();
  const onUpload = vi.fn(async (file: File) => `uploads/user-1/${file.name}`);
  const result = render(
    <MemoryRouter initialEntries={[`/books/${book.slug}/cover`]}>
      <I18nProvider>
        <Cover
          book={book}
          pages={pages}
          urlFor={urlFor}
          role={caller.role ?? "admin"}
          currentUserId={caller.currentUserId ?? "user-1"}
          onRectify={onRectify}
          onUpload={onUpload}
        />
      </I18nProvider>
    </MemoryRouter>,
  );
  return { ...result, onRectify, onUpload };
}

function control(container: HTMLElement, selector: string): HTMLInputElement {
  const node = container.querySelector(selector);
  expect(node, `missing control: ${selector}`).not.toBeNull();
  return node as HTMLInputElement;
}

function submitted(onRectify: ReturnType<typeof vi.fn>): CoverRectification {
  expect(onRectify, "onRectify must be called once").toHaveBeenCalledTimes(1);
  return onRectify.mock.calls[0]![0] as CoverRectification;
}

describe("Cover — galerie des vignettes de P1 (UI-15)", () => {
  it("affiche une vignette par page analysée, par son URL signée", () => {
    const { container } = renderCover();
    const items = [...container.querySelectorAll("[data-cover-page]")];
    expect(items.map((item) => item.getAttribute("data-cover-page"))).toEqual(["1", "2", "3"]);

    const image = items[2]!.querySelector("img");
    // La vignette vient du champ `thumbnail` de `pages.json`, pas d'un chemin reconstruit.
    expect(image?.getAttribute("src")).toBe(urlFor(PAGES[2]!.thumbnail));
  });

  it("affiche la couverture actuelle du document", () => {
    const { container } = renderCover();
    const current = container.querySelector("[data-cover-current]");
    expect(current, "missing the current cover").not.toBeNull();
    expect(current?.querySelector("img")?.getAttribute("src")).toBe(urlFor(BOOK.cover!.uri));
  });

  it("reste utilisable pour un document sans couverture, issu d'un batch", () => {
    // P2-07 : chaque document d'un batch s'ouvre individuellement et reçoit les mêmes
    // rectifications qu'un document One Shot. Rien dans l'écran ne dépend donc du mode
    // d'ingestion, et l'absence de couverture ne doit pas le vider.
    const fromBatch = { ...BOOK, cover: null } as unknown as BookModel;
    const { container } = renderCover(fromBatch);
    expect(container.querySelectorAll("[data-cover-page]").length).toBe(3);
    for (const operation of ["select_page", "crop", "upload", "isbn"]) {
      expect(
        container.querySelector(`[data-cover-submit="${operation}"]`),
        `missing rectification: ${operation}`,
      ).not.toBeNull();
    }
  });
});

describe("Cover — les quatre rectifications (UI-15)", () => {
  it("sélectionne une autre page du document", () => {
    const { container, onRectify } = renderCover();
    fireEvent.click(control(container, '[data-cover-page="3"] button'));
    fireEvent.click(control(container, '[data-cover-submit="select_page"]'));

    expect(submitted(onRectify)).toEqual({ operation: "select_page", page: 3 });
  });

  it("recadre la couverture en fractions de la page", () => {
    const { container, onRectify } = renderCover();
    // `CropBox` est exprimée en fractions de largeur et de hauteur, entre 0 et 1 :
    // une boîte en pixels dépendrait de la résolution de rendu.
    const box = { left: 0.1, top: 0, right: 1, bottom: 0.75 };
    for (const [side, value] of Object.entries(box)) {
      fireEvent.change(control(container, `[data-crop="${side}"]`), {
        target: { value: String(value) },
      });
    }
    fireEvent.click(control(container, '[data-cover-submit="crop"]'));

    const rectification = submitted(onRectify);
    expect(rectification.operation).toBe("crop");
    expect(rectification.crop).toEqual(box);
  });

  it("téléverse une image et n'envoie que l'URI du téléversement", async () => {
    const { container, onRectify, onUpload } = renderCover();
    const file = new File(["png"], "couverture.png", { type: "image/png" });
    fireEvent.change(control(container, "[data-cover-upload]"), { target: { files: [file] } });
    fireEvent.click(control(container, '[data-cover-submit="upload"]'));

    // Les octets passent par l'URL signée de `POST /uploads` ; la rectification ne
    // porte que l'URI obtenue, jamais le fichier.
    await waitFor(() => expect(onUpload).toHaveBeenCalledWith(file));
    await waitFor(() => expect(onRectify).toHaveBeenCalledTimes(1));
    expect(submitted(onRectify)).toEqual({
      operation: "upload",
      upload_uri: "uploads/user-1/couverture.png",
    });
  });

  it("recadre la page sélectionnée dans la galerie, et non la couverture actuelle", () => {
    // Sans `page`, `cover_ops` retombe sur la page de la couverture actuelle : on
    // recadrerait une autre page que celle que la galerie montre comme choisie.
    const { container, onRectify } = renderCover();
    fireEvent.click(control(container, '[data-cover-page="3"] button'));
    fireEvent.click(control(container, '[data-cover-submit="crop"]'));

    expect(submitted(onRectify).page).toBe(3);
  });

  it("n'envoie pas un recadrage vide ou inversé", () => {
    // Ce bouton-ci n'est jamais désactivé — une boîte a toujours des valeurs : c'est
    // donc la garde du code qui est vérifiée ici, et non l'attribut `disabled`.
    const { container, onRectify } = renderCover();
    for (const [side, value] of Object.entries({ left: 0.8, top: 0, right: 0.2, bottom: 0.5 })) {
      fireEvent.change(control(container, `[data-crop="${side}"]`), {
        target: { value: String(value) },
      });
    }
    fireEvent.click(control(container, '[data-cover-submit="crop"]'));
    expect(onRectify).not.toHaveBeenCalled();
  });

  it("récupère la couverture par ISBN", () => {
    const { container, onRectify } = renderCover();
    fireEvent.change(control(container, "[data-cover-isbn]"), {
      target: { value: "978-2-0812-3456-7" },
    });
    fireEvent.click(control(container, '[data-cover-submit="isbn"]'));

    const rectification = submitted(onRectify);
    expect(rectification.operation).toBe("isbn");
    expect(rectification.isbn).toBe("978-2-0812-3456-7");
  });

  it("n'envoie pas une rectification incomplète", () => {
    // Sans page sélectionnée ni ISBN saisi, le corps serait refusé par l'API : mieux
    // vaut ne pas l'envoyer que d'afficher une erreur serveur.
    const { container, onRectify } = renderCover();
    fireEvent.click(control(container, '[data-cover-submit="isbn"]'));
    fireEvent.click(control(container, '[data-cover-submit="upload"]'));
    expect(onRectify).not.toHaveBeenCalled();
  });

  it("n'affiche aucun libellé en clé de traduction brute", () => {
    const { container } = renderCover();
    expect(container.textContent ?? "").not.toMatch(/\bcover\.[a-zA-Z.]+/);
  });
});

// T-059 — une rectification de couverture dépense des appels de modèle (P2).
//
// Ce que l'API refuse réellement, lu dans `routes/cover.py` :
// `POST /books/{slug}/cover` exige `require_role(Role.TESTER)` puis `owned_book` — le
// propriétaire du document, ou un `admin` (ROLE-13). La galerie des vignettes reste
// lisible : seule la rectification est réservée.
describe("Cover — rectification conditionnée au rôle et au propriétaire (ROLE-10, ROLE-13)", () => {
  const OPERATIONS = ["select_page", "crop", "upload", "isbn"] as const;
  const FOREIGN = { ...BOOK, owner_id: "user-2" } as unknown as BookModel;

  function submits(container: HTMLElement): number {
    return OPERATIONS.filter(
      (operation) => container.querySelector(`[data-cover-submit="${operation}"]`) !== null,
    ).length;
  }

  it("offre les quatre rectifications au propriétaire ayant le rôle minimum", () => {
    // `tester` est exactement le minimum de la route : il doit suffire.
    const { container } = renderCover(BOOK, PAGES, { role: "tester", currentUserId: "user-1" });
    expect(submits(container)).toBe(OPERATIONS.length);
  });

  it("n'offre aucune rectification sous le rôle minimum de la route", () => {
    const { container } = renderCover(BOOK, PAGES, { role: "viewer", currentUserId: "user-1" });
    expect(submits(container)).toBe(0);
  });

  it("n'offre aucune rectification sur le document d'un autre utilisateur", () => {
    const { container } = renderCover(FOREIGN, PAGES, { role: "tester", currentUserId: "user-1" });
    expect(submits(container)).toBe(0);
  });

  it("garde les rectifications pour un admin sur le document d'un autre utilisateur", () => {
    const { container } = renderCover(FOREIGN, PAGES, { role: "admin", currentUserId: "user-1" });
    expect(submits(container)).toBe(OPERATIONS.length);
  });

  it("laisse la galerie et la couverture actuelle visibles sans droit d'écriture", () => {
    const { container } = renderCover(FOREIGN, PAGES, { role: "tester", currentUserId: "user-1" });
    expect(container.querySelectorAll("[data-cover-page]").length).toBe(PAGES.length);
    expect(container.querySelector("[data-cover-current]")).not.toBeNull();
  });
});
