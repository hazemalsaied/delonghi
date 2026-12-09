/**
 * Bibliothèque (UI-11) : la grille des couvertures, filtrable par langue, statut,
 * auteur, thème et niveau de droits.
 *
 * Les filtres se **cumulent** : chaque critère restreint la liste, aucun ne remplace
 * un autre. Ils lisent les champs réels de `GET /books` — `main_language`, `state`,
 * `rights_level`, et, pour l'auteur et le thème, les métadonnées (`metadata_explicit`,
 * `metadata_implicit`), qui ne sont pas des champs propres du document.
 *
 * Les valeurs proposées sont celles **présentes** dans la bibliothèque : une langue
 * qu'aucun document n'utilise n'a pas à être offerte. La page reçoit les documents en
 * props, pour que T-051 puisse l'alimenter par des JSON statiques (UI-03).
 */

import { useMemo, useState } from "react";
import { Link } from "react-router-dom";

import type { components } from "@/api/schema";
import { Text } from "@/components/Text";
import { useT } from "@/i18n";
import { useDocumentStateLabel } from "@/lib/documentState";

type Book = components["schemas"]["Book"];

type Criterion = "language" | "state" | "author" | "theme" | "rights";
type Selection = Record<Criterion, string>;

const NONE = "";
const EMPTY_SELECTION: Selection = {
  language: NONE,
  state: NONE,
  author: NONE,
  theme: NONE,
  rights: NONE,
};

/** Les auteurs déclarés d'un document (`metadata_explicit.authors`, GEN-14). */
function authorsOf(book: Book): string[] {
  const value = (book.metadata_explicit ?? {})["authors"]?.value;
  if (Array.isArray(value)) {
    return value.map((author) => String(author));
  }
  return value === null || value === undefined ? [] : [String(value)];
}

/** Les thèmes déduits d'un document (`metadata_implicit.themes`, générés). */
function themesOf(book: Book): string[] {
  return (book.metadata_implicit?.themes ?? []).map((theme) => theme.name);
}

function languagesOf(book: Book): string[] {
  const all = [book.main_language, ...(book.languages ?? [])];
  return [...new Set(all.filter((code): code is string => typeof code === "string"))];
}

function matches(book: Book, selection: Selection): boolean {
  if (selection.language !== NONE && !languagesOf(book).includes(selection.language)) {
    return false;
  }
  if (selection.state !== NONE && book.state !== selection.state) {
    return false;
  }
  if (selection.rights !== NONE && book.rights_level !== selection.rights) {
    return false;
  }
  if (selection.author !== NONE && !authorsOf(book).includes(selection.author)) {
    return false;
  }
  return !(selection.theme !== NONE && !themesOf(book).includes(selection.theme));
}

function sortedUnique(values: string[]): string[] {
  return [...new Set(values)].sort((a, b) => a.localeCompare(b, "fr"));
}

/** Le nom de la langue dans la langue de l'interface, ou son code à défaut.
 *
 * `und` (langue indéterminée, que P0 peut poser) est traité avant `Intl`, qui le rend
 * « root » — un terme de spécification, pas un libellé pour un lecteur.
 */
function languageName(code: string, undetermined: string): string {
  if (code === "und") {
    return undetermined;
  }
  try {
    return new Intl.DisplayNames(["fr"], { type: "language" }).of(code) ?? code;
  } catch {
    return code;
  }
}

export function Library({ books }: { books: Book[] }) {
  const t = useT();
  const [selection, setSelection] = useState<Selection>(EMPTY_SELECTION);

  // Les libellés des états viennent de `lib/documentState.ts` : la revue groupée d'un
  // lot (UI-22) montre les mêmes, et deux copies de la table dériveraient à la première
  // valeur ajoutée au domaine.
  const stateLabel = useDocumentStateLabel();
  // Les autres libellés d'énumération : une entrée de traduction par valeur, écrite en
  // clair, pour que `fr.json` reste le reflet exact de ce que l'on affiche.
  const rightsLabels: Record<string, string> = {
    public_domain: t("library.rights.publicDomain"),
    licensed: t("library.rights.licensed"),
    copyrighted: t("library.rights.copyrighted"),
  };

  const options = useMemo(
    () => ({
      language: sortedUnique(books.flatMap(languagesOf)),
      state: sortedUnique(books.map((book) => book.state)),
      author: sortedUnique(books.flatMap(authorsOf)),
      theme: sortedUnique(books.flatMap(themesOf)),
      rights: sortedUnique(books.map((book) => book.rights_level)),
    }),
    [books],
  );

  const filters: { name: Criterion; label: string; format: (value: string) => string }[] = [
    {
      name: "language",
      label: t("library.filters.language"),
      format: (v) => languageName(v, t("library.languages.undetermined")),
    },
    { name: "state", label: t("library.filters.state"), format: (v) => stateLabel(v) },
    { name: "author", label: t("library.filters.author"), format: (v) => v },
    { name: "theme", label: t("library.filters.theme"), format: (v) => v },
    { name: "rights", label: t("library.filters.rights"), format: (v) => rightsLabels[v] ?? v },
  ];

  const visible = books.filter((book) => matches(book, selection));

  return (
    <section className="space-y-4 p-4">
      <Text as="h1" className="text-lg font-semibold">
        {t("library.title")}
      </Text>

      <div className="flex flex-wrap gap-3">
        {filters.map((filter) => (
          <label key={filter.name} className="flex flex-col gap-1 text-xs">
            <span className="text-muted-foreground">{filter.label}</span>
            <select
              data-filter={filter.name}
              value={selection[filter.name]}
              onChange={(event) =>
                setSelection((previous) => ({ ...previous, [filter.name]: event.target.value }))
              }
              className="rounded-md border border-border bg-background px-2 py-1 text-sm"
            >
              <option value={NONE}>{t("library.filters.all")}</option>
              {options[filter.name].map((value) => (
                <option key={value} value={value}>
                  {filter.format(value)}
                </option>
              ))}
            </select>
          </label>
        ))}
      </div>

      {visible.length === 0 ? (
        <div data-empty>
          <Text className="text-sm text-muted-foreground">{t("library.empty")}</Text>
        </div>
      ) : (
        <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
          {visible.map((book) => (
            <li key={book.slug} data-book={book.slug} className="space-y-2">
              {/* Deux liens distincts, et non un seul : le lecteur (UI-12) et la fiche
                  (UI-13) sont deux écrans, et la fiche n'était atteignable depuis nulle
                  part — donc la couverture et les traductions non plus, qui n'ont de lien
                  que depuis elle. */}
              <Link
                data-book-reader
                to={`/books/${book.slug}`}
                className="block space-y-2 hover:underline"
              >
                {book.cover === null || book.cover === undefined ? null : (
                  <img
                    src={book.cover.thumb_uri}
                    alt={t("library.coverAlt")}
                    loading="lazy"
                    className="aspect-2/3 w-full rounded-md border border-border object-cover"
                  />
                )}
                <Text className="text-sm font-medium">
                  {(book.metadata_explicit ?? {})["title"]?.value === undefined
                    ? book.original_filename
                    : String((book.metadata_explicit ?? {})["title"]?.value)}
                </Text>
              </Link>
              <Text className="text-xs text-muted-foreground">
                {stateLabel(book.state)}
              </Text>
              <Link
                data-book-sheet
                to={`/books/${book.slug}/document`}
                className="text-xs hover:underline"
              >
                {t("library.sheet")}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
