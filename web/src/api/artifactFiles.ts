/**
 * Chargement des artefacts d'un document par URL signée (NFR-20, UI-12, UI-23).
 *
 * `GET /books/{slug}/artifacts` ne renvoie jamais d'octets : il renvoie, pour chaque
 * chemin, une URL signée à durée limitée. Ces objets n'apparaissent dans aucune route,
 * donc dans aucun schéma OpenAPI de l'API : leurs types viennent de
 * `web/artifacts.openapi.json`, exporté des modèles Pydantic par
 * `scripts/export_artifact_schemas.py`.
 *
 * **La version fait partie de l'adresse.** La route liste `runs/{slug}/` en entier,
 * donc *toutes* les versions du document. On adresse donc chaque artefact par son
 * chemin exact, construit depuis `slug` et `current_version` selon §6
 * (`runs/{slug}/v{n}/{NN}_{étape}/`) : chercher « le fichier qui finit par
 * `05_extract/pages.jsonl` » renverrait celui de la première version venue — `v1`
 * pour un document réingéré, et `v10` avant `v2` dans un tri lexicographique — en
 * affichant silencieusement un texte extrait périmé.
 *
 * C'est le seul module, avec `api/client.ts`, autorisé à nommer `fetch` : une URL
 * signée Cloud Storage n'est pas l'API, et le client généré ne peut pas la servir.
 * Une garde de test le vérifie (`tests/unit/web/test_front_socle.py`).
 */

import type { components as api } from "./schema";
import type { components } from "./artifacts";

export type PageText = components["schemas"]["PageText"];
export type Chunk = components["schemas"]["Chunk"];
export type AnalyzedPage = components["schemas"]["AnalyzedPage"];
export type PreanalysisResult = components["schemas"]["PreanalysisResult"];
export type ArtifactLink = api["schemas"]["ArtifactLink"];

/** Noms de dossiers d'étapes de §6 (`delonghi.core.paths.STEP_DIRS`). */
export const PAGES_FILE = "05_extract/pages.jsonl";
export const CHUNKS_FILE = "12_chunks/chunks.jsonl";
export const PREANALYSIS_FILE = "01_preanalysis/pages.json";
export const SOURCE_PDF = "source.pdf";

/**
 * Les artefacts d'une version précise d'un document, indexés par chemin exact.
 *
 * `urlFor` accepte un chemin complet `runs/…` tel que le pipeline l'écrit — c'est la
 * forme que portent `ImageElement.path` et `Book.chunks_uri`.
 */
export class ArtifactIndex {
  private readonly urls: Map<string, string>;
  private readonly versionPrefix: string;
  private readonly documentPrefix: string;

  constructor(links: ArtifactLink[], slug: string, version: number) {
    this.urls = new Map(links.map((link) => [link.path, link.signed_url]));
    this.documentPrefix = `runs/${slug}/`;
    this.versionPrefix = `${this.documentPrefix}v${version}/`;
  }

  /** L'URL signée d'un chemin complet, tel que le pipeline l'a écrit. */
  urlFor(path: string): string | undefined {
    return this.urls.get(path);
  }

  /** L'URL signée d'un artefact de la version courante (`runs/{slug}/v{n}/…`). */
  versionFile(relativePath: string): string | undefined {
    return this.urls.get(`${this.versionPrefix}${relativePath}`);
  }

  /** L'URL signée d'un artefact du document, hors version (`runs/{slug}/source.pdf`). */
  documentFile(relativePath: string): string | undefined {
    return this.urls.get(`${this.documentPrefix}${relativePath}`);
  }
}

async function readText(url: string): Promise<string> {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`artifact fetch failed with ${response.status}: ${url}`);
  }
  return response.text();
}

/**
 * Dépose un fichier sur l'URL signée obtenue de `POST /uploads` (API-03, NFR-20).
 *
 * C'est ici et non dans `api/documents.ts` parce qu'une URL signée Cloud Storage n'est
 * pas l'API : elle n'apparaît dans aucun schéma OpenAPI, le client généré ne peut donc
 * pas la servir, et ce module est l'un des deux seuls autorisés à nommer `fetch`.
 * L'API ne voit jamais les octets du fichier, seulement l'`upload_uri` qui en résulte.
 */
export async function putToSignedUrl(signedUrl: string, file: File): Promise<void> {
  const response = await fetch(signedUrl, { method: "PUT", body: file });
  if (!response.ok) {
    throw new Error(`upload failed with ${response.status}`);
  }
}

/**
 * Les pages analysées par P1, avec le chemin de leur vignette (UI-15).
 *
 * `01_preanalysis/pages.json` est un JSON, pas un JSONL : P1 l'écrit d'un bloc. Seules
 * les pages analysées y figurent — les `n` premières et les `m` dernières (P1-01,
 * P1-02) —, ce qui est exactement la galerie que l'écran de couverture propose.
 */
export async function loadPreanalysisPages(index: ArtifactIndex): Promise<AnalyzedPage[]> {
  const url = index.versionFile(PREANALYSIS_FILE);
  if (url === undefined) {
    return [];
  }
  const result = JSON.parse(await readText(url)) as PreanalysisResult;
  return result.pages;
}

/** Les lignes d'un artefact JSONL, décodées une par une (une page, un chunk). */
export async function loadJsonl<T>(url: string): Promise<T[]> {
  const body = await readText(url);
  return body
    .split("\n")
    .filter((line) => line.trim() !== "")
    .map((line) => JSON.parse(line) as T);
}

/** Le texte extrait, page par page, de la version courante. */
export async function loadPages(index: ArtifactIndex): Promise<PageText[]> {
  const url = index.versionFile(PAGES_FILE);
  return url === undefined ? [] : loadJsonl<PageText>(url);
}

/**
 * Les chunks du document. `chunks_uri` est le chemin que P12 a écrit : on le préfère
 * au chemin reconstruit, puisqu'il est la seule source qui ne puisse pas se tromper
 * de version.
 */
export async function loadChunks(
  index: ArtifactIndex,
  chunksUri?: string | null,
): Promise<Chunk[]> {
  const url =
    chunksUri === undefined || chunksUri === null
      ? index.versionFile(CHUNKS_FILE)
      : index.urlFor(chunksUri);
  return url === undefined ? [] : loadJsonl<Chunk>(url);
}
