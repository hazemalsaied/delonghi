/**
 * Éléments d'une page (UI-23) : notes de bas de page, images, tableaux et figures,
 * avec leurs légendes.
 *
 * Les éléments arrivent en props — le champ `elements` d'une ligne de
 * `05_extract/pages.jsonl` — et leur type est **généré** depuis les modèles Pydantic
 * (`@/api/artifacts`), donc discriminé par `kind` : le compilateur refuse de lire le
 * `call` d'une image ou les `cells` d'une note.
 *
 * Un tableau est rendu en `<table>` et non en texte : les cellules fusionnées
 * (`row_span`, `col_span`) font partie de la structure du tableau, et un rendu qui les
 * aplatit perd l'information que P5 a extraite.
 *
 * `urlFor` traduit le chemin de stockage d'une image en URL signée (NFR-20). Sans
 * elle, le genre de l'élément et sa légende sont affichés, mais pas l'image : un
 * chemin `runs/…` n'est pas une URL et ne s'afficherait pas.
 */

import type { components } from "@/api/artifacts";
import { Text } from "@/components/Text";
import { useT } from "@/i18n";

type FootnoteElement = components["schemas"]["FootnoteElement"];
type ImageElement = components["schemas"]["ImageElement"];
type TableElement = components["schemas"]["TableElement"];
type TableCell = components["schemas"]["TableCell"];

export type PageElement = FootnoteElement | ImageElement | TableElement;

type UrlResolver = (path: string) => string | undefined;

type PageElementsProps = {
  elements: PageElement[];
  urlFor?: UrlResolver;
};

/** Les cellules groupées par ligne, chaque ligne triée par colonne. */
function rowsOf(cells: TableCell[]): TableCell[][] {
  const byRow = new Map<number, TableCell[]>();
  for (const cell of cells) {
    const row = byRow.get(cell.row) ?? [];
    row.push(cell);
    byRow.set(cell.row, row);
  }
  return [...byRow.entries()]
    .sort(([a], [b]) => a - b)
    .map(([, row]) => [...row].sort((a, b) => a.col - b.col));
}

function Caption({ caption }: { caption?: string | null }) {
  if (caption === null || caption === undefined || caption === "") {
    return null;
  }
  return (
    <Text as="figcaption" className="text-muted-foreground">
      {caption}
    </Text>
  );
}

function Footnote({ element }: { element: FootnoteElement }) {
  return (
    <li data-element="footnote" className="flex gap-2 text-sm">
      <Text as="sup" className="shrink-0 font-medium">
        {element.call}
      </Text>
      <Text>{element.text}</Text>
    </li>
  );
}

function Illustration(props: { element: ImageElement; label: string; urlFor?: UrlResolver }) {
  const { element, label, urlFor } = props;
  const source = urlFor?.(element.path);
  return (
    <li data-element={element.kind} className="space-y-1 text-sm">
      {source === undefined ? (
        <Text className="text-muted-foreground">{label}</Text>
      ) : (
        <img src={source} alt={element.caption ?? label} loading="lazy" />
      )}
      <Caption caption={element.caption} />
    </li>
  );
}

function Table({ element }: { element: TableElement }) {
  return (
    <li data-element="table" className="space-y-1 text-sm">
      <table className="w-full border-collapse border border-border text-left">
        {element.caption === null || element.caption === undefined ? null : (
          <caption className="caption-bottom pt-1 text-left text-muted-foreground">
            <Text as="span">{element.caption}</Text>
          </caption>
        )}
        <tbody>
          {rowsOf(element.cells).map((row, index) => (
            <tr key={index}>
              {row.map((cell) => (
                // `dir="auto"` est porté par la cellule elle-même, et non par un
                // conteneur intérieur : c'est la cellule qui est le bloc de texte, et
                // sa structure (`rowSpan`, `colSpan`) doit rester sur le même élément.
                <td
                  key={`${cell.row}-${cell.col}`}
                  rowSpan={cell.row_span}
                  colSpan={cell.col_span}
                  dir="auto"
                  className="border border-border px-2 py-1"
                >
                  {cell.text}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </li>
  );
}

export function PageElements({ elements, urlFor }: PageElementsProps) {
  const t = useT();

  // `ImageElement` couvre les deux genres d'illustration : un libellé par genre, avec
  // une clé de traduction écrite en clair pour chacun.
  const illustrationLabels: Record<ImageElement["kind"], string> = {
    "image": t("elements.image"),
    "figure": t("elements.figure"),
  };

  if (elements.length === 0) {
    return null;
  }
  return (
    <ul className="space-y-3">
      {elements.map((element) => {
        if (element.kind === "footnote") {
          return <Footnote key={element.id} element={element} />;
        }
        if (element.kind === "table") {
          return <Table key={element.id} element={element} />;
        }
        // Reste `ImageElement`, dont le discriminant porte les deux genres.
        return (
          <Illustration
            key={element.id}
            element={element}
            label={illustrationLabels[element.kind]}
            urlFor={urlFor}
          />
        );
      })}
    </ul>
  );
}
