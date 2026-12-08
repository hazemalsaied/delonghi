/**
 * Panneau latéral du lecteur (UI-12) : les sept vues du document — table des matières,
 * structure, plan de résumés, résumés, métadonnées, traductions et chunks.
 *
 * Tout vient de `GET /books/{slug}` (le modèle `Book` porte ces sept champs), sauf les
 * chunks, qui sont un artefact à part (`chunks_uri`) chargé par URL signée et passé en
 * props. Une seule vue est montée à la fois : les listes d'un livre de six cents pages
 * n'ont pas à être dans le DOM pour qu'un onglet soit atteignable.
 *
 * Tout texte venu du document passe par `Text` (NFR-ML-04) — un titre de chapitre
 * arabe dans un panneau à l'interface française.
 */

import { useState } from "react";

import type { components as artifacts } from "@/api/artifacts";
import type { components } from "@/api/schema";
import { Text } from "@/components/Text";
import { GeneratedBadge } from "@/components/GeneratedBadge";
import { useT } from "@/i18n";
import { cn } from "@/lib/utils";

type Book = components["schemas"]["Book"];
type Chunk = artifacts["schemas"]["Chunk"];

export const SIDE_PANEL_TABS = [
  "toc",
  "structure",
  "summary-plan",
  "summaries",
  "metadata",
  "translations",
  "chunks",
] as const;

export type SidePanelTab = (typeof SIDE_PANEL_TABS)[number];

type SidePanelProps = {
  book: Book;
  chunks: Chunk[];
  onPageSelected?: (page: number) => void;
  className?: string;
};

/** Un nœud de structure et ses descendants, en liste imbriquée. */
type StructureNode = NonNullable<Book["structure"]>;

function StructureTree(props: { node: StructureNode; onPageSelected?: (page: number) => void }) {
  const { node, onPageSelected } = props;
  const children = (node.children ?? []) as StructureNode[];
  return (
    <li>
      <button
        type="button"
        className="text-left hover:underline"
        onClick={() => onPageSelected?.(node.page_start)}
      >
        <Text as="span">{node.title}</Text>
      </button>
      {children.length === 0 ? null : (
        <ul className="ml-4 space-y-1 border-l border-border pl-2">
          {children.map((child) => (
            <StructureTree key={child.id} node={child} onPageSelected={onPageSelected} />
          ))}
        </ul>
      )}
    </li>
  );
}

/** Une valeur de métadonnée explicite, qui peut être une chaîne ou une liste.
 *
 * Une valeur structurée n'est pas sérialisée en JSON à l'écran : la fiche du document
 * (UI-13, T-047) est l'écran qui saura l'afficher avec sa provenance.
 */
function formatValue(value: unknown, unsupported: string): string {
  if (Array.isArray(value)) {
    return value.map((item) => formatValue(item, unsupported)).join(", ");
  }
  if (value === null || value === undefined) {
    return "";
  }
  return typeof value === "object" ? unsupported : String(value);
}

function Empty() {
  const t = useT();
  return <Text className="text-sm text-muted-foreground">{t("reader.empty")}</Text>;
}

export function SidePanel({ book, chunks, onPageSelected, className }: SidePanelProps) {
  const t = useT();
  const [tab, setTab] = useState<SidePanelTab>("toc");

  const labels: Record<SidePanelTab, string> = {
    toc: t("reader.toc"),
    structure: t("reader.structure"),
    "summary-plan": t("reader.summaryPlan"),
    summaries: t("reader.summaries"),
    metadata: t("reader.metadata"),
    translations: t("reader.translations"),
    chunks: t("reader.chunks"),
  };

  const implicit = book.metadata_implicit;
  const themes = implicit?.themes ?? [];
  // Les champs à valeur par défaut côté Pydantic sont optionnels dans le schéma généré.
  const toc = book.toc ?? [];
  const summaries = book.summaries ?? [];
  const translations = book.translations ?? [];
  const explicit = book.metadata_explicit ?? {};

  return (
    <aside className={cn("flex flex-col gap-3", className)}>
      <nav className="flex flex-wrap gap-1">
        {SIDE_PANEL_TABS.map((name) => (
          <button
            key={name}
            type="button"
            data-tab={name}
            aria-pressed={tab === name}
            onClick={() => setTab(name)}
            className={cn(
              "rounded-md px-2 py-1 text-xs",
              tab === name ? "bg-primary text-primary-foreground" : "hover:bg-accent",
            )}
          >
            {labels[name]}
          </button>
        ))}
      </nav>

      <div data-panel={tab} className="min-h-0 overflow-auto text-sm">
        {tab === "toc" ? (
          toc.length === 0 ? (
            <Empty />
          ) : (
            <ol className="space-y-1">
              {toc.map((entry) => (
                <li key={entry.id} style={{ marginInlineStart: `${(entry.level - 1) * 12}px` }}>
                  <button
                    type="button"
                    className="text-left hover:underline"
                    disabled={entry.pdf_page === null || entry.pdf_page === undefined}
                    onClick={() =>
                      entry.pdf_page === null || entry.pdf_page === undefined
                        ? undefined
                        : onPageSelected?.(entry.pdf_page)
                    }
                  >
                    <Text as="span">{entry.title}</Text>
                  </button>
                </li>
              ))}
            </ol>
          )
        ) : null}

        {tab === "structure" ? (
          book.structure === null || book.structure === undefined ? (
            <Empty />
          ) : (
            <ul className="space-y-1">
              <StructureTree node={book.structure} onPageSelected={onPageSelected} />
            </ul>
          )
        ) : null}

        {tab === "summary-plan" ? (
          book.summary_plan === null || book.summary_plan === undefined ? (
            <Empty />
          ) : (
            <ul className="space-y-2">
              {(book.summary_plan.units ?? []).map((unit) => (
                <li key={unit.id} className="space-y-1">
                  <Text className="font-medium">{unit.title}</Text>
                  <Text className="text-muted-foreground">{unit.rationale}</Text>
                </li>
              ))}
            </ul>
          )
        ) : null}

        {tab === "summaries" ? (
          summaries.length === 0 ? (
            <Empty />
          ) : (
            <ul className="space-y-3">
              {summaries.map((summary) => (
                <li key={summary.id} className="space-y-1">
                  <GeneratedBadge />
                  <Text className="whitespace-pre-wrap">{summary.text}</Text>
                </li>
              ))}
            </ul>
          )
        ) : null}

        {tab === "metadata" ? (
          <dl className="space-y-2">
            {Object.entries(explicit).map(([name, field]) => (
              <div key={name}>
                <dt className="text-xs text-muted-foreground">{name}</dt>
                <dd>
                  <Text as="span">{formatValue(field.value, t("reader.unsupportedValue"))}</Text>
                </dd>
              </div>
            ))}
            {themes.length === 0 ? null : (
              <div>
                <dt className="flex items-center gap-2 text-xs text-muted-foreground">
                  {t("reader.themes")}
                  <GeneratedBadge />
                </dt>
                <dd>
                  <Text as="span">{themes.map((theme) => theme.name).join(", ")}</Text>
                </dd>
              </div>
            )}
          </dl>
        ) : null}

        {tab === "translations" ? (
          translations.length === 0 ? (
            <Empty />
          ) : (
            <ul className="space-y-3">
              {translations.map((translation) => (
                <li key={translation.id} className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="text-xs text-muted-foreground">
                      {translation.target_lang}
                    </span>
                    <GeneratedBadge />
                  </div>
                  <Text className="whitespace-pre-wrap">{translation.text}</Text>
                </li>
              ))}
            </ul>
          )
        ) : null}

        {tab === "chunks" ? (
          chunks.length === 0 ? (
            <Empty />
          ) : (
            <ul className="space-y-3">
              {chunks.map((chunk) => (
                <li key={chunk.id} className="space-y-1">
                  <Text className="text-xs text-muted-foreground">
                    {chunk.node_path.join(" › ")}
                  </Text>
                  <Text className="whitespace-pre-wrap">{chunk.text}</Text>
                </li>
              ))}
            </ul>
          )
        ) : null}
      </div>
    </aside>
  );
}
