/**
 * Fiche du document (UI-13) : métadonnées explicites et implicites **éditables**, avec
 * leur provenance et leur confiance, et le registre de consommation en tableau et en
 * graphique, par étape et par modèle.
 *
 * **Provenance et confiance ne sont pas décoratives.** Un titre lu sur la page de garde
 * (`source: "page:1"`), un titre trouvé chez OpenLibrary (`external:…`) et un titre
 * deviné par un modèle (`generated`) sont trois choses différentes ; les afficher à
 * l'identique ferait corriger les bons champs et laisser passer les mauvais. Une
 * confiance absente reste absente : l'afficher comme « 0 » laisserait croire à une
 * mesure là où il n'y en a pas (une valeur saisie à la main n'est pas incertaine, elle
 * est non mesurée).
 *
 * **Le corps du PATCH ne porte que des valeurs nues.** La provenance `manual` est posée
 * par la route (GEN-14), jamais envoyée d'ici : un client qui pourrait se déclarer
 * `extracted` ferait écraser une correction humaine par la prochaine passe automatique,
 * ce qui est exactement ce que GEN-15 interdit.
 *
 * L'écran reçoit tout en props et remonte l'enregistrement par `onSaveMetadata` : il ne
 * parle pas à l'API. C'est la précondition d'UI-03 — T-051 pourra servir cette fiche à
 * un `viewer` depuis un JSON statique sans la toucher.
 */

import { useState } from "react";
import { Link } from "react-router-dom";

import type { components } from "@/api/schema";
import { GeneratedBadge } from "@/components/GeneratedBadge";
import { Button } from "@/components/ui/button";
import { Text } from "@/components/Text";
import { useT } from "@/i18n";
import { atLeast } from "@/lib/roles";

type BookModel = components["schemas"]["Book"];
type Role = components["schemas"]["Role"];
type MetadataPatch = components["schemas"]["MetadataPatch"];
type UsageSummary = components["schemas"]["UsageSummary"];
type UsageTotals = components["schemas"]["UsageTotals"];

type BookProps = {
  book: BookModel;
  usage: UsageSummary;
  /** Le rôle de l'appelant, venu de `GET /me` (ROLE-11) ; `undefined` tant qu'il charge. */
  role: Role | undefined;
  /** L'identifiant de l'appelant, pour savoir s'il possède le document (ROLE-13). */
  currentUserId: string;
  /**
   * Le job le plus récent de ce document (SEQ-16), `null` tant qu'aucun n'existe ou
   * n'a pu être lu. Sans lui, le suivi d'UI-20 n'a aucun lien depuis la fiche : le
   * `job_id` ne survivait qu'à la réponse du lancement.
   */
  latestJobId: string | null;
  onSaveMetadata: (patch: MetadataPatch) => void;
};

/** Les catégories de `ImplicitMetadata` (P10-01), dans l'ordre où elles sont montrées. */
const IMPLICIT_CATEGORIES = [
  "themes",
  "subjects",
  "disciplines",
  "keywords",
  "periods",
  "places",
  "persons",
  "organizations",
  "works",
] as const;

type ImplicitCategory = (typeof IMPLICIT_CATEGORIES)[number];

/**
 * La valeur d'un champ, telle qu'on la saisit.
 *
 * `Field.value` est un `JsonValue` : une chaîne, un nombre, une liste d'auteurs. On
 * l'édite comme du texte, et une liste se saisit séparée par des virgules — c'est ainsi
 * que `authors` reste modifiable sans imposer une grammaire à l'utilisateur.
 */
function asText(value: unknown): string {
  if (value === null || value === undefined) {
    return "";
  }
  return Array.isArray(value) ? value.map((item) => String(item)).join(", ") : String(value);
}

/** Les termes d'un champ ou d'une catégorie, saisis séparés par des virgules. */
function asTerms(text: string): string[] {
  return text
    .split(",")
    .map((term) => term.trim())
    .filter((term) => term !== "");
}

/**
 * La valeur à renvoyer pour un champ explicite.
 *
 * On ne renvoie une liste que si la valeur d'origine en était une : transformer
 * « Ibn Khaldoun, Paris » en liste parce qu'elle contient une virgule changerait le type
 * d'un titre sous-titré.
 */
function editedValue(original: unknown, text: string): string | string[] {
  return Array.isArray(original) ? asTerms(text) : text;
}

/** Le total d'une ligne du registre, dans l'ordre des colonnes du tableau. */
function cells(totals: UsageTotals): (string | number)[] {
  return [
    totals.calls,
    totals.input_tokens,
    totals.cached_input_tokens,
    totals.output_tokens,
    totals.pages,
    totals.cost_usd,
  ];
}

/**
 * Le graphique du registre : un diagramme à barres en SVG en ligne.
 *
 * Aucune bibliothèque de graphiques n'est déclarée dans `web/package.json` et la
 * spécification n'en prévoit aucune (UI-01 nomme React, Vite, shadcn/ui, TanStack Query,
 * React Router et pdf.js) : en ajouter une pour un diagramme à barres demanderait un
 * ADR. Chaque barre porte sa valeur en `data-value`, ce qui la rend vérifiable sans
 * mesurer sa géométrie.
 */
function UsageChart({ scope, totals }: { scope: string; totals: Record<string, UsageTotals> }) {
  const entries = Object.entries(totals);
  const rowHeight = 22;
  const labelWidth = 150;
  const barWidth = 240;
  // `|| 1` : un registre dont tous les coûts sont nuls ne doit pas diviser par zéro.
  const maximum = Math.max(...entries.map(([, item]) => item.cost_usd), 0) || 1;

  return (
    <svg
      data-usage-chart={scope}
      role="img"
      width={labelWidth + barWidth + 60}
      height={Math.max(entries.length * rowHeight, rowHeight)}
      className="max-w-full"
    >
      {entries.map(([name, item], index) => {
        const y = index * rowHeight;
        return (
          <g key={name}>
            <text x={0} y={y + 14} className="fill-muted-foreground text-[10px]">
              {name}
            </text>
            <rect
              data-usage-bar={name}
              data-value={item.cost_usd}
              x={labelWidth}
              y={y + 4}
              width={Math.max((item.cost_usd / maximum) * barWidth, 1)}
              height={rowHeight - 10}
              className="fill-primary"
            />
            <text
              x={labelWidth + barWidth + 6}
              y={y + 14}
              className="fill-muted-foreground text-[10px]"
            >
              {item.cost_usd}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

/** Un tableau du registre, une ligne par étape ou par modèle (USE-05). */
function UsageTable({
  scope,
  rowAttribute,
  totals,
  columns,
  nameLabel,
}: {
  scope: string;
  rowAttribute: "data-usage-step" | "data-usage-model";
  totals: Record<string, UsageTotals>;
  columns: string[];
  nameLabel: string;
}) {
  return (
    <table data-usage-table={scope} className="w-full text-xs">
      <thead>
        <tr className="text-left text-muted-foreground">
          <th scope="col">{nameLabel}</th>
          {columns.map((column) => (
            <th key={column} scope="col" className="text-right font-normal">
              {column}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {Object.entries(totals).map(([name, item]) => (
          <tr key={name} {...{ [rowAttribute]: name }} className="border-t border-border">
            <td dir="auto">{name}</td>
            {cells(item).map((value, index) => (
              <td key={columns[index]} className="text-right tabular-nums">
                {value}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function Book({
  book,
  usage,
  role,
  currentUserId,
  latestJobId,
  onSaveMetadata,
}: BookProps) {
  const t = useT();
  // `PATCH /books/{slug}/metadata` exige le rôle `tester` et le document de l'appelant
  // (`owned_book`, ROLE-13) ; un `admin` passe outre. Offrir le bouton à un `viewer` ou
  // sur le document d'autrui serait promettre une écriture que l'API refuse.
  const canWrite =
    atLeast(role, "tester") && (book.owner_id === currentUserId || atLeast(role, "admin"));
  const explicit = book.metadata_explicit ?? {};
  const implicit = book.metadata_implicit ?? null;

  // Ce que l'utilisateur a réellement modifié, et rien d'autre : réenvoyer tous les
  // champs reposerait `manual` sur ceux qu'il n'a pas touchés, et les rendrait du même
  // coup inatteignables par une prochaine passe automatique (GEN-15).
  const [explicitEdits, setExplicitEdits] = useState<Record<string, string>>({});
  const [implicitEdits, setImplicitEdits] = useState<Partial<Record<ImplicitCategory, string>>>({});

  const save = () => {
    const patch: MetadataPatch = {};
    if (Object.keys(explicitEdits).length > 0) {
      patch.explicit = Object.fromEntries(
        Object.entries(explicitEdits).map(([name, text]) => [
          name,
          editedValue(explicit[name]?.value, text),
        ]),
      );
    }
    if (Object.keys(implicitEdits).length > 0) {
      // Une catégorie absente du corps est laissée telle quelle, une liste vide la vide
      // (P10-05) : seules les catégories touchées sont envoyées.
      patch.implicit = Object.fromEntries(
        Object.entries(implicitEdits).map(([category, text]) => [category, asTerms(text ?? "")]),
      );
    }
    onSaveMetadata(patch);
  };

  // Les libellés des catégories, écrits en clair : une clé construite
  // (`t(`book.implicit.${category}`)`) rendrait ces neuf entrées invisibles pour la
  // garde d'UI-04, qui lit les appels littéraux à `t("…")`.
  const implicitLabels: Record<ImplicitCategory, string> = {
    themes: t("book.implicit.themes"),
    subjects: t("book.implicit.subjects"),
    disciplines: t("book.implicit.disciplines"),
    keywords: t("book.implicit.keywords"),
    periods: t("book.implicit.periods"),
    places: t("book.implicit.places"),
    persons: t("book.implicit.persons"),
    organizations: t("book.implicit.organizations"),
    works: t("book.implicit.works"),
  };

  const columns = [
    t("book.usage.calls"),
    t("book.usage.inputTokens"),
    t("book.usage.cachedInputTokens"),
    t("book.usage.outputTokens"),
    t("book.usage.pages"),
    t("book.usage.cost"),
  ];
  const ledgerIsEmpty =
    Object.keys(usage.by_step ?? {}).length === 0 && Object.keys(usage.by_model ?? {}).length === 0;

  const scopes = [
    {
      scope: "by_step" as const,
      rowAttribute: "data-usage-step" as const,
      totals: usage.by_step ?? {},
      title: t("book.usage.byStep"),
      nameLabel: t("book.usage.step"),
    },
    {
      scope: "by_model" as const,
      rowAttribute: "data-usage-model" as const,
      totals: usage.by_model ?? {},
      title: t("book.usage.byModel"),
      nameLabel: t("book.usage.model"),
    },
  ];

  return (
    <section className="space-y-8 p-4">
      <header className="space-y-1">
        <Text as="h1" className="text-lg font-semibold">
          {asText(explicit["title"]?.value) || book.original_filename}
        </Text>
        <Text className="text-xs text-muted-foreground">{book.slug}</Text>
        <nav className="flex flex-wrap gap-3 text-sm">
          <Link to={`/books/${book.slug}`} className="hover:underline">
            {t("book.links.reader")}
          </Link>
          <Link to={`/books/${book.slug}/cover`} className="hover:underline">
            {t("book.links.cover")}
          </Link>
          <Link to={`/books/${book.slug}/translations`} className="hover:underline">
            {t("book.links.translations")}
          </Link>
          {/* Suivi du job le plus récent (UI-20, SEQ-16) : sans ce lien, l'écran de
              suivi livré par T-049 ne s'atteignait qu'en connaissant déjà son
              `job_id`, perdu dès que l'écran de lancement était quitté. */}
          {latestJobId !== null ? (
            <Link to={`/jobs/${latestJobId}`} className="hover:underline">
              {t("book.links.jobs")}
            </Link>
          ) : null}
        </nav>
      </header>

      <section className="space-y-3">
        <Text as="h2" className="text-sm font-semibold">
          {t("book.explicit.title")}
        </Text>
        {Object.keys(explicit).length === 0 ? (
          <Text className="text-sm text-muted-foreground">{t("book.explicit.empty")}</Text>
        ) : (
          <ul className="space-y-3">
            {Object.entries(explicit).map(([name, field]) => (
              <li
                key={name}
                data-metadata-field={name}
                data-source={field.source}
                // Une confiance absente n'est pas une confiance nulle : l'attribut est
                // alors absent lui aussi, et non `"0"`.
                {...(field.confidence === null || field.confidence === undefined
                  ? {}
                  : { "data-confidence": String(field.confidence) })}
                className="space-y-1"
              >
                <label className="flex flex-col gap-1 text-xs">
                  <span className="text-muted-foreground">{name}</span>
                  <input
                    data-metadata-input={name}
                    dir="auto"
                    value={explicitEdits[name] ?? asText(field.value)}
                    onChange={(event) =>
                      setExplicitEdits((previous) => ({ ...previous, [name]: event.target.value }))
                    }
                    className="rounded-md border border-border bg-background px-2 py-1 text-sm"
                  />
                </label>
                <Text className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                  <span>
                    {t("book.field.source")} {field.source}
                  </span>
                  <span>
                    {t("book.field.confidence")}{" "}
                    {field.confidence === null || field.confidence === undefined
                      ? t("book.field.noConfidence")
                      : field.confidence}
                  </span>
                  {field.generated_by === null || field.generated_by === undefined ? null : (
                    <GeneratedBadge />
                  )}
                </Text>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="space-y-3">
        <div className="flex items-center gap-2">
          <Text as="h2" className="text-sm font-semibold">
            {t("book.implicit.title")}
          </Text>
          <GeneratedBadge />
        </div>
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {IMPLICIT_CATEGORIES.map((category) => {
            const entities = implicit?.[category] ?? [];
            return (
              <li key={category} data-implicit-field={category} className="space-y-1">
                <label className="flex flex-col gap-1 text-xs">
                  <span className="flex items-center gap-2 text-muted-foreground">
                    {implicitLabels[category]}
                    {entities.length === 0 ? null : <GeneratedBadge />}
                  </span>
                  <input
                    data-implicit-input={category}
                    dir="auto"
                    value={
                      implicitEdits[category] ?? entities.map((entity) => entity.name).join(", ")
                    }
                    onChange={(event) =>
                      setImplicitEdits((previous) => ({
                        ...previous,
                        [category]: event.target.value,
                      }))
                    }
                    className="rounded-md border border-border bg-background px-2 py-1 text-sm"
                  />
                </label>
              </li>
            );
          })}
        </ul>
        {canWrite ? (
          <Button data-metadata-save onClick={save}>
            {t("book.save")}
          </Button>
        ) : null}
      </section>

      <section className="space-y-4">
        <Text as="h2" className="text-sm font-semibold">
          {t("book.usage.title")}
        </Text>
        {ledgerIsEmpty ? (
          <div data-usage-empty>
            <Text className="text-sm text-muted-foreground">{t("book.usage.empty")}</Text>
          </div>
        ) : null}
        {scopes.map(({ scope, rowAttribute, totals, title, nameLabel }) => (
          <div key={scope} className="space-y-2">
            <Text as="h3" className="text-xs font-medium text-muted-foreground">
              {title}
            </Text>
            <UsageTable
              scope={scope}
              rowAttribute={rowAttribute}
              totals={totals}
              columns={columns}
              nameLabel={nameLabel}
            />
            <UsageChart scope={scope} totals={totals} />
          </div>
        ))}
      </section>
    </section>
  );
}
