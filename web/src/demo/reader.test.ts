// Exigences visées : UI-03, UI-12, NFR-03 — le lecteur de démonstration lit ses
// artefacts sous `/demo/files/…`, jamais par le client généré ni par URL signée, et un
// artefact absent (document partiellement publié, illustration non exportée par
// `scripts/build_demo.py`) ne fait pas échouer le chargement.
//
// `fetch` est bouchonné (QA-06) : aucun appel réseau. Ce fichier n'est pas traçable par
// `scripts/trace.py` (il ne lit que les docstrings Python) ; la traçabilité passe par
// `tests/unit/web/test_demo_reader.py`.

import { afterEach, describe, expect, it, vi } from "vitest";

import type { components as artifacts } from "@/api/artifacts";
import type { components } from "@/api/schema";
import { loadDemoBook, loadDemoReaderArtifacts } from "@/demo/reader";

type Book = components["schemas"]["Book"];
type PageText = artifacts["schemas"]["PageText"];

const SLUG = "tour-du-monde-0a1b2c3d";

function book(overrides: Partial<Book> = {}): Book {
  return {
    slug: SLUG,
    sha256: "a".repeat(64),
    original_filename: "tour-du-monde.pdf",
    owner_id: "demo",
    current_version: 1,
    is_demo: true,
    rights_level: "public_domain",
    state: "completed",
    ...overrides,
  } as unknown as Book;
}

function page(elements: PageText["elements"] = []): PageText {
  return { index: 1, text: "…", engine: "native", confidence: 1, elements } as PageText;
}

/** Route les requêtes selon leur URL et leur méthode, par un petit routeur de test. */
function stubFetch(routes: Record<string, { status?: number; body?: string }>) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    const key = `${method} ${url}`;
    const route = routes[key] ?? routes[url];
    if (route === undefined) {
      return new Response(null, { status: 404 });
    }
    return new Response(route.body ?? "", { status: route.status ?? 200 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("loadDemoBook (UI-03, NFR-03)", () => {
  it("lit le document sous /demo/books/{slug}.json", async () => {
    stubFetch({
      [`GET /demo/books/${SLUG}.json`]: { body: JSON.stringify(book()) },
    });
    const result = await loadDemoBook(SLUG);
    expect(result?.slug).toBe(SLUG);
  });

  it("renvoie undefined pour un document non publié, sans lever (UI-03)", async () => {
    stubFetch({});
    const result = await loadDemoBook("inconnu-00000000");
    expect(result).toBeUndefined();
  });
});

describe("loadDemoReaderArtifacts — artefact absent (UI-03, NFR-03)", () => {
  it("adresse chaque artefact sous /demo/files/, par son chemin logique exact", async () => {
    const fetchMock = stubFetch({
      [`HEAD /demo/files/runs/${SLUG}/source.pdf`]: { status: 200 },
      [`GET /demo/files/runs/${SLUG}/v1/05_extract/pages.jsonl`]: {
        body: `${JSON.stringify(page())}\n`,
      },
      [`GET /demo/files/runs/${SLUG}/v1/12_chunks/chunks.jsonl`]: { status: 200, body: "" },
    });

    const artifacts = await loadDemoReaderArtifacts(book());

    expect(artifacts.pdfUrl).toBe(`/demo/files/runs/${SLUG}/source.pdf`);
    expect(artifacts.pages).toHaveLength(1);
    expect(artifacts.chunks).toEqual([]);
    for (const call of fetchMock.mock.calls) {
      expect(String(call[0])).toMatch(/^\/demo\/files\/|^\/demo\/books\//);
    }
  });

  it("renvoie pdfUrl undefined quand le PDF source n'a pas été exporté", async () => {
    stubFetch({
      [`HEAD /demo/files/runs/${SLUG}/source.pdf`]: { status: 404 },
      [`GET /demo/files/runs/${SLUG}/v1/05_extract/pages.jsonl`]: { status: 404 },
      [`GET /demo/files/runs/${SLUG}/v1/12_chunks/chunks.jsonl`]: { status: 404 },
    });

    const artifacts = await loadDemoReaderArtifacts(book());

    expect(artifacts.pdfUrl).toBeUndefined();
  });

  it("reste lisible quand l'extraction ou les chunks manquent (document partiel)", async () => {
    stubFetch({
      [`HEAD /demo/files/runs/${SLUG}/source.pdf`]: { status: 200 },
      [`GET /demo/files/runs/${SLUG}/v1/05_extract/pages.jsonl`]: { status: 404 },
      [`GET /demo/files/runs/${SLUG}/v1/12_chunks/chunks.jsonl`]: { status: 404 },
    });

    const artifacts = await loadDemoReaderArtifacts(book());

    expect(artifacts.pdfUrl).toBeDefined();
    expect(artifacts.pages).toEqual([]);
    expect(artifacts.chunks).toEqual([]);
  });

  it("préfère chunks_uri à la convention de chemin quand il est posé", async () => {
    stubFetch({
      [`HEAD /demo/files/runs/${SLUG}/source.pdf`]: { status: 200 },
      [`GET /demo/files/runs/${SLUG}/v1/05_extract/pages.jsonl`]: { status: 404 },
      [`GET /demo/files/runs/${SLUG}/v1/12_chunks/chunks.jsonl`]: {
        body: `${JSON.stringify({ id: "wrong" })}\n`,
      },
      [`GET /demo/files/runs/${SLUG}/v1/chunks-ailleurs.jsonl`]: {
        body: `${JSON.stringify({ id: "right" })}\n`,
      },
    });

    const artifacts = await loadDemoReaderArtifacts(
      book({ chunks_uri: `runs/${SLUG}/v1/chunks-ailleurs.jsonl` }),
    );

    expect(artifacts.chunks).toEqual([{ id: "right" }]);
  });

  it("n'offre une illustration que si build_demo.py l'a réellement exportée", async () => {
    const imagePage = page([
      {
        id: "img-1",
        kind: "image",
        page: 1,
        bbox: { x0: 0, y0: 0, x1: 1, y1: 1 },
        height: 10,
        caption: null,
        path: `runs/${SLUG}/v1/05_extract/images/p0001_1.png`,
      },
    ] as unknown as PageText["elements"]);
    stubFetch({
      [`HEAD /demo/files/runs/${SLUG}/source.pdf`]: { status: 200 },
      [`GET /demo/files/runs/${SLUG}/v1/05_extract/pages.jsonl`]: {
        body: `${JSON.stringify(imagePage)}\n`,
      },
      [`GET /demo/files/runs/${SLUG}/v1/12_chunks/chunks.jsonl`]: { status: 200, body: "" },
      // Pas exportée par `build_demo.py` (seuls le PDF, l'extraction, les chunks et la
      // couverture le sont) : l'illustration doit rester un repli, jamais une image
      // cassée.
      [`HEAD /demo/files/runs/${SLUG}/v1/05_extract/images/p0001_1.png`]: { status: 404 },
    });

    const artifacts = await loadDemoReaderArtifacts(book());

    expect(artifacts.urlFor(`runs/${SLUG}/v1/05_extract/images/p0001_1.png`)).toBeUndefined();
  });
});
