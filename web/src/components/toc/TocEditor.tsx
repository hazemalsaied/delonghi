/**
 * Correction de la table des matières (UI-14).
 *
 * Trois choses se tiennent côte à côte, et c'est le fond de l'exigence : les **images
 * des pages** que P4 a rendues, la **table éditable**, et la **page du PDF** d'une
 * entrée. Sans les images on corrige de mémoire ; sans la page du PDF on ne peut pas
 * vérifier qu'une entrée pointe au bon endroit.
 *
 * **Les quatre statuts de P6-06 ne se présentent pas à l'identique.** `verified` est le
 * seul qui ne demande rien ; `shifted`, `fuzzy` et `missing` portent donc une marque
 * d'attention. Les montrer pareils ferait valider d'un clic une table dont un quart des
 * entrées pointe à côté.
 *
 * **Ce que le corps n'emporte pas est aussi important que ce qu'il emporte.** Les
 * entrées reçues portent `source`, `match_score` et `matched_text` ; `TocEntryInput` ne
 * les accepte pas. Les deux dernières sont les mesures de P6 — ce qu'il a trouvé et à
 * quel point cela ressemblait — et la provenance est posée par le noyau. Les renvoyer
 * écraserait un constat par une saisie, et une entrée corrigée perdrait la trace de la
 * raison pour laquelle elle avait été signalée.
 *
 * Le composant est à la fois un écran du §16.2 (`/books/:slug/toc`) et un morceau de
 * l'écran de revue (UI-22) : il reçoit tout en props et remonte la correction par
 * `onSave`, sans jamais parler à l'API.
 */

import { useState } from "react";

import type { components } from "@/api/schema";
import { GeneratedBadge } from "@/components/GeneratedBadge";
import { PdfPane } from "@/components/reader/PdfPane";
import { Text } from "@/components/Text";
import { Button } from "@/components/ui/button";
import { useT } from "@/i18n";

type TocEntry = components["schemas"]["TocEntry"];
type TocEntryInput = components["schemas"]["TocEntryInput"];
type TocPageImage = components["schemas"]["TocPageImage"];

type TocEditorProps = {
  entries: TocEntry[];
  pageImages: TocPageImage[];
  /** Le PDF original, par URL signée ; absent si P0 n'a rien déposé. */
  pdfUrl?: string;
  onSave: (entries: TocEntryInput[]) => void;
};

/** Les champs qu'un humain édite (UI-14), tenus comme du texte pendant la saisie. */
type Draft = {
  title: string;
  level: string;
  declaredRaw: string;
  pdfPage: string;
};

const ZOOM_STEP = 1.25;
/** Plancher du zoom : une suite de réductions ne doit pas faire disparaître l'image. */
const MIN_ZOOM = 0.25;

function draftOf(entry: TocEntry): Draft {
  return {
    title: entry.title,
    level: String(entry.level),
    declaredRaw: entry.declared_page_raw ?? "",
    pdfPage: entry.pdf_page === null || entry.pdf_page === undefined ? "" : String(entry.pdf_page),
  };
}

/** Le numéro de page saisi, ou `null` : `pdf_page` est contraint à `>= 1`, et `0` serait
 * refusé par la route. Une saisie vide veut dire « inconnue », pas « page zéro ». */
function pageOrNull(value: string): number | null {
  const page = Number.parseInt(value, 10);
  return Number.isFinite(page) && page >= 1 ? page : null;
}

export function TocEditor({ entries, pageImages, pdfUrl, onSave }: TocEditorProps) {
  const t = useT();
  const [drafts, setDrafts] = useState<Record<string, Draft>>(() =>
    Object.fromEntries(entries.map((entry) => [entry.id, draftOf(entry)])),
  );
  const [zoom, setZoom] = useState(1);
  const [openId, setOpenId] = useState<string | null>(null);

  /**
   * Resynchronisation sur les entrées reçues quand le serveur les a **régénérées**.
   *
   * Les identifiants d'entrées sont déterministes (`t{index:03d}`, P4) : après un passage
   * `article → livre`, qui relance P4 à P8, les brouillons d'avant se superposeraient aux
   * nouvelles entrées de même identifiant, et un enregistrement écraserait la table
   * régénérée. La comparaison porte sur le contenu, pour qu'un refetch de fond au contenu
   * identique n'efface pas la saisie en cours.
   */
  const signature = JSON.stringify(entries);
  const [known, setKnown] = useState(signature);
  const [reloaded, setReloaded] = useState(false);
  if (known !== signature) {
    setKnown(signature);
    setDrafts(Object.fromEntries(entries.map((entry) => [entry.id, draftOf(entry)])));
    setOpenId(null);
    setReloaded(true);
  }

  // Écrits en clair : la garde d'UI-04 lit les appels littéraux à `t("…")`, et une clé
  // construite rendrait ces quatre libellés invisibles pour elle.
  const statusLabels: Record<string, string> = {
    "verified": t("toc.status.verified"),
    "shifted": t("toc.status.shifted"),
    "fuzzy": t("toc.status.fuzzy"),
    "missing": t("toc.status.missing"),
  };

  const draft = (entry: TocEntry): Draft => drafts[entry.id] ?? draftOf(entry);

  const edit = (id: string, field: keyof Draft, value: string) =>
    setDrafts((previous) => ({
      ...previous,
      [id]: { ...(previous[id] ?? { title: "", level: "1", declaredRaw: "", pdfPage: "" }), [field]: value },
    }));

  const openEntry = entries.find((entry) => entry.id === openId);
  const openPage = openEntry === undefined ? null : pageOrNull(draft(openEntry).pdfPage);

  const save = () => {
    // La table entière est renvoyée : `PUT /books/{slug}/toc` **remplace**, donc une
    // entrée omise serait supprimée. Corriger une ligne ne doit pas effacer les autres.
    onSave(
      entries.map((entry) => {
        const current = draft(entry);
        return {
          id: entry.id,
          title: current.title,
          level: Number.parseInt(current.level, 10) || entry.level,
          kind: entry.kind,
          // Le **numéro imprimé** est la seule de ces trois valeurs qu'un humain
          // saisit. Le système de numérotation et la valeur numérique en sont dérivés
          // par l'analyseur du noyau (`parse_page_number`, celui de P4), qui les relit
          // à la réception : ce que le client envoie ici est donc repris tel quel pour
          // la lisibilité du corps, et ne décide de rien. Les dériver côté client
          // dupliquerait l'analyseur ; les laisser au client les rendrait falsifiables.
          declared_page_raw: current.declaredRaw === "" ? null : current.declaredRaw,
          declared_page_system: entry.declared_page_system,
          declared_page_value: entry.declared_page_value,
          pdf_page: pageOrNull(current.pdfPage),
        } as TocEntryInput;
      }),
    );
  };

  return (
    <section className="space-y-4 p-4">
      <header className="flex flex-wrap items-center gap-3">
        <Text as="h2" className="text-sm font-semibold">
          {t("toc.title")}
        </Text>
        <GeneratedBadge />
        {reloaded ? (
          <span data-toc-reloaded role="status" className="text-sm text-muted-foreground">
            {t("toc.reloaded")}
          </span>
        ) : null}
      </header>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-3">
          {pageImages.length === 0 ? (
            <div data-toc-images-empty>
              <Text className="text-sm text-muted-foreground">{t("toc.noPageImage")}</Text>
            </div>
          ) : (
            <>
              <div className="flex items-center gap-2">
                <Button data-toc-zoom-out variant="outline" onClick={() => setZoom((z) => Math.max(MIN_ZOOM, z / ZOOM_STEP))}>
                  {t("toc.zoomOut")}
                </Button>
                <Button data-toc-zoom-in variant="outline" onClick={() => setZoom((z) => z * ZOOM_STEP)}>
                  {t("toc.zoomIn")}
                </Button>
              </div>
              {/* Le facteur pilote la largeur rendue : l'image n'est pas re-téléchargée,
                  et un zoom qui ne change pas la taille affichée n'est pas un zoom. */}
              <div data-toc-images data-zoom={zoom} className="max-h-[70vh] space-y-3 overflow-auto">
                {pageImages.map((page) => (
                  <img
                    key={page.path}
                    src={page.signed_url}
                    alt={t("toc.pageAlt")}
                    style={{ width: `${zoom * 100}%` }}
                    className="max-w-none rounded-md border border-border"
                  />
                ))}
              </div>
            </>
          )}

          {pdfUrl === undefined ? (
            <div data-toc-no-source>
              <Text className="text-sm text-muted-foreground">{t("toc.noSource")}</Text>
            </div>
          ) : openPage === null ? null : (
            <div data-toc-pdf className="space-y-1">
              <Text className="text-xs text-muted-foreground">{t("toc.pdfPane")}</Text>
              <PdfPane url={pdfUrl} page={openPage} />
            </div>
          )}
        </div>

        <ul className="space-y-3">
          {entries.map((entry) => {
            const current = draft(entry);
            const status = entry.status ?? undefined;
            const needsAttention = status !== undefined && status !== "verified";
            return (
              <li
                key={entry.id}
                data-toc-entry={entry.id}
                {...(status === undefined ? {} : { "data-status": status })}
                // Présent pour `shifted`, `fuzzy` et `missing` seulement : ce sont les
                // trois statuts qui demandent quelque chose à l'humain (P6-06).
                {...(needsAttention ? { "data-attention": "true" } : {})}
                className={
                  needsAttention
                    ? "space-y-2 rounded-md border-2 border-amber-500 p-3"
                    : "space-y-2 rounded-md border border-border p-3"
                }
              >
                <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                  <span data-toc-status>{statusLabels[status ?? ""] ?? t("toc.status.unknown")}</span>
                  {/* Offert dès qu'une page est connue, même sans PDF source : c'est
                      l'absence du PDF qui est signalée, pas l'entrée qui devient
                      incorrecte. */}
                  {current.pdfPage === "" ? null : (
                    <Button data-toc-open={entry.id} variant="outline" onClick={() => setOpenId(entry.id)}>
                      {t("toc.openPdfPage")}
                    </Button>
                  )}
                </div>

                <label className="flex flex-col gap-1 text-xs">
                  <span className="text-muted-foreground">{t("toc.fields.title")}</span>
                  <input
                    data-toc-title={entry.id}
                    dir="auto"
                    value={current.title}
                    onChange={(event) => edit(entry.id, "title", event.target.value)}
                    className="rounded-md border border-border bg-background px-2 py-1 text-sm"
                  />
                </label>

                <div className="flex flex-wrap gap-2">
                  <label className="flex flex-col gap-1 text-xs">
                    <span className="text-muted-foreground">{t("toc.fields.level")}</span>
                    <input
                      data-toc-level={entry.id}
                      type="number"
                      min={1}
                      value={current.level}
                      onChange={(event) => edit(entry.id, "level", event.target.value)}
                      className="w-20 rounded-md border border-border bg-background px-2 py-1 text-sm"
                    />
                  </label>
                  <label className="flex flex-col gap-1 text-xs">
                    <span className="text-muted-foreground">{t("toc.fields.declaredPage")}</span>
                    <input
                      data-toc-declared={entry.id}
                      dir="auto"
                      value={current.declaredRaw}
                      onChange={(event) => edit(entry.id, "declaredRaw", event.target.value)}
                      className="w-24 rounded-md border border-border bg-background px-2 py-1 text-sm"
                    />
                  </label>
                  <label className="flex flex-col gap-1 text-xs">
                    <span className="text-muted-foreground">{t("toc.fields.pdfPage")}</span>
                    <input
                      data-toc-pdf-page={entry.id}
                      type="number"
                      min={1}
                      value={current.pdfPage}
                      onChange={(event) => edit(entry.id, "pdfPage", event.target.value)}
                      className="w-24 rounded-md border border-border bg-background px-2 py-1 text-sm"
                    />
                  </label>
                </div>
              </li>
            );
          })}
        </ul>
      </div>

      <Button data-toc-save onClick={save}>
        {t("toc.save")}
      </Button>
    </section>
  );
}
