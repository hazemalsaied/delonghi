// Exigences visées : UI-12 et UI-23 — le lecteur affiche le contenu extrait et les
// éléments de la **version courante** du document, obtenus par URL signée (NFR-20).
// `fetch` est bouchonné : aucun appel réseau (QA-06).
// Ces tests ne sont pas traçables par `scripts/trace.py` (il ne lit que les docstrings
// des tests Python) : la traçabilité est assurée par `tests/unit/web/test_reader.py`.

import { afterEach, describe, expect, it, vi } from "vitest";

import {
  ArtifactIndex,
  CHUNKS_FILE,
  PAGES_FILE,
  SOURCE_PDF,
  loadChunks,
  loadJsonl,
  loadPages,
  type ArtifactLink,
} from "@/api/artifactFiles";

const SLUG = "muqaddima-0a1b2c3d";

/** Ce que renvoie `GET /books/{slug}/artifacts` : **toutes** les versions du document. */
const LINKS: ArtifactLink[] = [
  { path: `runs/${SLUG}/${SOURCE_PDF}`, signed_url: "https://signed.test/source" },
  { path: `runs/${SLUG}/v1/${PAGES_FILE}`, signed_url: "https://signed.test/v1-pages" },
  { path: `runs/${SLUG}/v2/${PAGES_FILE}`, signed_url: "https://signed.test/v2-pages" },
  { path: `runs/${SLUG}/v10/${PAGES_FILE}`, signed_url: "https://signed.test/v10-pages" },
  { path: `runs/${SLUG}/v10/${CHUNKS_FILE}`, signed_url: "https://signed.test/v10-chunks" },
  {
    path: `runs/${SLUG}/v10/05_extract/images/p0012_1.png`,
    signed_url: "https://signed.test/image",
  },
];

function stubFetch(body: string) {
  const fetchMock = vi.fn(async () => new Response(body, { status: 200 }));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("ArtifactIndex", () => {
  it("adresse les artefacts de la version demandée, et pas d'une autre", () => {
    const index = new ArtifactIndex(LINKS, SLUG, 2);
    expect(index.versionFile(PAGES_FILE)).toBe("https://signed.test/v2-pages");
  });

  it("ne confond pas v10 avec v1 (le tri des chemins est lexicographique)", () => {
    // C'est le piège : une recherche par suffixe renverrait `v1` pour une version 10,
    // et le lecteur afficherait un texte extrait périmé sans rien signaler.
    const index = new ArtifactIndex(LINKS, SLUG, 10);
    expect(index.versionFile(PAGES_FILE)).toBe("https://signed.test/v10-pages");

    const first = new ArtifactIndex(LINKS, SLUG, 1);
    expect(first.versionFile(PAGES_FILE)).toBe("https://signed.test/v1-pages");
  });

  it("trouve le PDF original, qui ne dépend d'aucune version", () => {
    const index = new ArtifactIndex(LINKS, SLUG, 10);
    expect(index.documentFile(SOURCE_PDF)).toBe("https://signed.test/source");
  });

  it("résout le chemin complet d'un élément de page", () => {
    const index = new ArtifactIndex(LINKS, SLUG, 10);
    expect(index.urlFor(`runs/${SLUG}/v10/05_extract/images/p0012_1.png`)).toBe(
      "https://signed.test/image",
    );
  });

  it("ne rend rien pour un artefact absent, au lieu de deviner", () => {
    const index = new ArtifactIndex(LINKS, SLUG, 3);
    expect(index.versionFile(PAGES_FILE)).toBeUndefined();
    expect(index.urlFor("runs/autre/source.pdf")).toBeUndefined();
  });
});

describe("loadJsonl", () => {
  it("décode une ligne par objet", async () => {
    stubFetch('{"index":1}\n{"index":2}\n');
    await expect(loadJsonl<{ index: number }>("https://signed.test/x")).resolves.toEqual([
      { index: 1 },
      { index: 2 },
    ]);
  });

  it("ignore les lignes vides, y compris sans saut de ligne final", async () => {
    stubFetch('{"index":1}\n\n   \n{"index":2}');
    const lines = await loadJsonl<{ index: number }>("https://signed.test/x");
    expect(lines).toHaveLength(2);
  });

  it("signale une réponse en erreur au lieu de rendre une liste vide", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("nope", { status: 403 })),
    );
    // Une URL signée expirée répond 403 : la confondre avec « aucun contenu » ferait
    // croire à un document vide.
    await expect(loadJsonl("https://signed.test/x")).rejects.toThrow(/403/);
  });
});

describe("chargement des artefacts du lecteur", () => {
  it("lit les pages de la version courante", async () => {
    const fetchMock = stubFetch('{"index":1,"text":"une page"}\n');
    const pages = await loadPages(new ArtifactIndex(LINKS, SLUG, 2));
    expect(pages).toHaveLength(1);
    expect(fetchMock).toHaveBeenCalledWith("https://signed.test/v2-pages");
  });

  it("préfère le `chunks_uri` du document au chemin reconstruit", async () => {
    const fetchMock = stubFetch('{"id":"c1"}\n');
    await loadChunks(new ArtifactIndex(LINKS, SLUG, 10), `runs/${SLUG}/v10/${CHUNKS_FILE}`);
    expect(fetchMock).toHaveBeenCalledWith("https://signed.test/v10-chunks");
  });

  it("rend une liste vide quand l'artefact n'existe pas encore", async () => {
    const fetchMock = stubFetch("");
    // Les chunks n'existent qu'après P12 : un document en cours d'analyse n'en a pas,
    // et ce n'est pas une erreur.
    await expect(loadChunks(new ArtifactIndex(LINKS, SLUG, 3), null)).resolves.toEqual([]);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
