/**
 * Écran de couverture (UI-15) : la galerie des vignettes de P1 et les quatre
 * rectifications — sélection d'une autre page, recadrage, téléversement, récupération
 * par ISBN.
 *
 * **Les vignettes sont celles que P1 a écrites**, lues dans
 * `01_preanalysis/pages.json` (`AnalyzedPage.thumbnail`) et servies par URL signée
 * (NFR-20). On ne reconstruit pas leur chemin : P1 est la seule source qui sache quelles
 * pages ont été analysées (les `n` premières et les `m` dernières, P1-01 et P1-02), et
 * un chemin deviné pointerait sur une page jamais rendue.
 *
 * **Les quatre rectifications sont le même appel**, `POST /books/{slug}/cover`,
 * distingué par `CoverRectification.operation` (P2-04). L'écran ne l'émet pas lui-même :
 * il remonte la rectification par `onRectify`. Il **refuse** d'en remonter une
 * incomplète — un ISBN vide, un téléversement sans fichier : l'API la rejetterait
 * (`INVALID_RECTIFICATION`), et mieux vaut ne rien envoyer que d'afficher une erreur de
 * serveur pour un champ laissé vide.
 *
 * Rien ici ne dépend du mode d'ingestion : un document issu d'un batch s'ouvre et se
 * rectifie comme un document One Shot (P2-07). C'est pourquoi l'écran est adressé par le
 * seul `slug`, et pourquoi l'absence de couverture ne le vide pas — un document de batch
 * en attente de revue n'en a pas encore.
 */

import { useState } from "react";

import type { components as artifacts } from "@/api/artifacts";
import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import { Text } from "@/components/Text";
import { useT } from "@/i18n";
import { atLeast } from "@/lib/roles";

type BookModel = components["schemas"]["Book"];
type Role = components["schemas"]["Role"];
type CoverRectification = components["schemas"]["CoverRectification"];
type CropBox = components["schemas"]["CropBox"];
type AnalyzedPage = artifacts["schemas"]["AnalyzedPage"];

type CoverProps = {
  book: BookModel;
  pages: AnalyzedPage[];
  urlFor: (path: string) => string | undefined;
  /** Le rôle de l'appelant, venu de `GET /me` (ROLE-11) ; `undefined` tant qu'il charge. */
  role: Role | undefined;
  /** L'identifiant de l'appelant, pour savoir s'il possède l'objet affiché (ROLE-13). */
  currentUserId: string;
  onRectify: (rectification: CoverRectification) => void;
  /** Téléverse l'image et renvoie l'`upload_uri` obtenue (`POST /uploads`). */
  onUpload: (file: File) => Promise<string>;
};

/** Les bords d'une `CropBox`, en fractions de la page (0 à 1). */
const CROP_SIDES = ["left", "top", "right", "bottom"] as const;

const DEFAULT_CROP: CropBox = { left: 0, top: 0, right: 1, bottom: 1 };

export function Cover({
  book,
  pages,
  urlFor,
  role,
  currentUserId,
  onRectify,
  onUpload,
}: CoverProps) {
  const t = useT();
  // `POST /books/{slug}/cover` exige le rôle `tester` et le document de l'appelant
  // (`owned_book`, ROLE-13) ; un `admin` passe outre. La galerie et la couverture
  // courante restent visibles : c'est la **rectification** qui est réservée, pas la
  // lecture. Une rectification dépense des appels de modèle en aval (P2 relancée), donc
  // l'offrir sans droit serait coûteux autant qu'inutile (ROLE-10).
  const canRectify =
    atLeast(role, "tester") && (book.owner_id === currentUserId || atLeast(role, "admin"));
  const [selectedPage, setSelectedPage] = useState<number | null>(book.cover?.source_page ?? null);
  const [crop, setCrop] = useState<CropBox>(DEFAULT_CROP);
  const [file, setFile] = useState<File | null>(null);
  const [isbn, setIsbn] = useState("");

  const coverUrl =
    book.cover === null || book.cover === undefined ? undefined : urlFor(book.cover.uri);

  // Écrits en clair, comme les autres libellés d'énumération : une clé construite
  // échapperait à la garde d'UI-04, qui lit les appels littéraux à `t("…")`.
  const sideLabels: Record<(typeof CROP_SIDES)[number], string> = {
    left: t("cover.side.left"),
    top: t("cover.side.top"),
    right: t("cover.side.right"),
    bottom: t("cover.side.bottom"),
  };

  const selectPage = () => {
    if (selectedPage !== null) {
      onRectify({ operation: "select_page", page: selectedPage });
    }
  };

  const cropCover = () => {
    // Une boîte vide ou inversée est refusée par la route : ne pas l'envoyer.
    if (crop.left >= crop.right || crop.top >= crop.bottom) {
      return;
    }
    // La page recadrée est celle que la galerie montre comme sélectionnée. Sans elle,
    // `cover_ops` retombe sur la page de la couverture actuelle : on recadrerait une
    // autre page que celle qu'on regarde.
    onRectify(
      selectedPage === null
        ? { operation: "crop", crop }
        : { operation: "crop", page: selectedPage, crop },
    );
  };

  const uploadCover = () => {
    if (file === null) {
      return;
    }
    // Les octets passent par l'URL signée de `POST /uploads` ; la rectification ne porte
    // que l'URI obtenue, jamais le fichier (NFR-20).
    void onUpload(file).then((upload_uri) => onRectify({ operation: "upload", upload_uri }));
  };

  const fetchByIsbn = () => {
    const value = isbn.trim();
    if (value !== "") {
      // L'ISBN est envoyé tel qu'il est imprimé sur le livre, tirets compris : la
      // normalisation est l'affaire du serveur (`delonghi.core.isbn`), pas celle d'un
      // client qui pourrait la faire autrement que lui.
      onRectify({ operation: "isbn", isbn: value });
    }
  };

  return (
    <section className="space-y-8 p-4">
      <header className="space-y-1">
        <Text as="h1" className="text-lg font-semibold">
          {t("cover.title")}
        </Text>
        <Text className="text-xs text-muted-foreground">{book.slug}</Text>
      </header>

      <section className="space-y-2">
        <Text as="h2" className="text-sm font-semibold">
          {t("cover.current")}
        </Text>
        {coverUrl === undefined ? (
          <Text className="text-sm text-muted-foreground">{t("cover.none")}</Text>
        ) : (
          <div data-cover-current className="w-40">
            <img
              src={coverUrl}
              alt={t("cover.currentAlt")}
              className="aspect-2/3 w-full rounded-md border border-border object-cover"
            />
          </div>
        )}
      </section>

      <section className="space-y-3">
        <Text as="h2" className="text-sm font-semibold">
          {t("cover.gallery")}
        </Text>
        {pages.length === 0 ? (
          <Text className="text-sm text-muted-foreground">{t("cover.noThumbnail")}</Text>
        ) : (
          <ul className="grid grid-cols-3 gap-3 sm:grid-cols-5 lg:grid-cols-8">
            {pages.map((page) => (
              <li key={page.index} data-cover-page={page.index} className="space-y-1">
                <button
                  type="button"
                  onClick={() => setSelectedPage(page.index)}
                  aria-pressed={selectedPage === page.index}
                  className={
                    selectedPage === page.index
                      ? "block w-full rounded-md ring-2 ring-primary"
                      : "block w-full rounded-md"
                  }
                >
                  <img
                    src={urlFor(page.thumbnail)}
                    alt={t("cover.pageAlt")}
                    loading="lazy"
                    className="aspect-2/3 w-full rounded-md border border-border object-cover"
                  />
                </button>
                <Text className="text-center text-xs text-muted-foreground">{page.index}</Text>
              </li>
            ))}
          </ul>
        )}
        {canRectify ? (
          <Button
            data-cover-submit="select_page"
            onClick={selectPage}
            disabled={selectedPage === null}
          >
            {t("cover.selectPage")}
          </Button>
        ) : null}
      </section>

      <section className="space-y-3">
        <Text as="h2" className="text-sm font-semibold">
          {t("cover.crop")}
        </Text>
        <Text className="text-xs text-muted-foreground">{t("cover.cropHint")}</Text>
        <div className="flex flex-wrap gap-3">
          {CROP_SIDES.map((side) => (
            <label key={side} className="flex flex-col gap-1 text-xs">
              <span className="text-muted-foreground">{sideLabels[side]}</span>
              <input
                data-crop={side}
                type="number"
                min={0}
                max={1}
                step={0.01}
                value={crop[side]}
                onChange={(event) =>
                  setCrop((previous) => ({ ...previous, [side]: Number(event.target.value) }))
                }
                className="w-24 rounded-md border border-border bg-background px-2 py-1 text-sm"
              />
            </label>
          ))}
        </div>
        {canRectify ? (
          <Button data-cover-submit="crop" onClick={cropCover}>
            {t("cover.applyCrop")}
          </Button>
        ) : null}
      </section>

      <section className="space-y-3">
        <Text as="h2" className="text-sm font-semibold">
          {t("cover.upload")}
        </Text>
        <input
          data-cover-upload
          type="file"
          accept="image/*"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          className="text-sm"
        />
        {canRectify ? (
          <Button data-cover-submit="upload" onClick={uploadCover} disabled={file === null}>
            {t("cover.applyUpload")}
          </Button>
        ) : null}
      </section>

      <section className="space-y-3">
        <Text as="h2" className="text-sm font-semibold">
          {t("cover.isbn")}
        </Text>
        <input
          data-cover-isbn
          value={isbn}
          onChange={(event) => setIsbn(event.target.value)}
          placeholder={t("cover.isbnPlaceholder")}
          className="rounded-md border border-border bg-background px-2 py-1 text-sm"
        />
        {canRectify ? (
          <Button data-cover-submit="isbn" onClick={fetchByIsbn} disabled={isbn.trim() === ""}>
            {t("cover.applyIsbn")}
          </Button>
        ) : null}
      </section>
    </section>
  );
}
