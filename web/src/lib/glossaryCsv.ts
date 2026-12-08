/**
 * Conversion du glossaire d'un profil de traduction depuis et vers du CSV (UI-18).
 *
 * Le format n'est pas normalisé par la spécification : il est fixé ici, en une seule
 * place, pour que l'export et l'import soient exactement réciproques. Un en-tête nommant
 * les champs de `GlossaryEntry`, puis une ligne par entrée.
 *
 * L'analyse est faite à la main plutôt qu'avec une bibliothèque : le format est
 * suffisamment petit pour cela, et une dépendance de plus demanderait un ADR. Elle gère
 * ce qu'un fichier réel contient — guillemets, virgules à l'intérieur d'un champ, fins
 * de ligne Windows, colonne `note` absente — et **ignore** une ligne trop courte plutôt
 * que d'inventer les champs manquants : une entrée de glossaire à moitié devinée
 * donnerait des écarts de traduction (`issues`, P11-06) qu'on croirait réels.
 */

import type { components } from "@/api/schema";

type GlossaryEntry = components["schemas"]["GlossaryEntry"];

export const GLOSSARY_CSV_HEADER = [
  "source_term",
  "source_lang",
  "target_term",
  "target_lang",
  "note",
] as const;

/** Les quatre champs sans lesquels une entrée n'existe pas (`note` est facultative). */
const REQUIRED = 4;

/** Un champ CSV : protégé par des guillemets s'il contient un séparateur ou un guillemet. */
function escapeField(value: string): string {
  return /[",\r\n]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value;
}

export function glossaryToCsv(entries: GlossaryEntry[]): string {
  const rows = entries.map((entry) =>
    [
      entry.source_term,
      entry.source_lang,
      entry.target_term,
      entry.target_lang,
      entry.note ?? "",
    ]
      .map((value) => escapeField(String(value)))
      .join(","),
  );
  return [GLOSSARY_CSV_HEADER.join(","), ...rows].join("\n") + "\n";
}

/**
 * Découpe un CSV en lignes de champs, en respectant les guillemets.
 *
 * Une fin de ligne **à l'intérieur** d'un champ protégé n'en termine pas la ligne : d'où
 * un seul passage caractère par caractère, et non un `split("\n")` suivi d'un
 * `split(",")`, qui couperait un champ multiligne en deux entrées.
 */
function parseRows(csv: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let field = "";
  let quoted = false;

  for (let i = 0; i < csv.length; i += 1) {
    const char = csv[i];
    if (quoted) {
      if (char === '"') {
        if (csv[i + 1] === '"') {
          field += '"';
          i += 1;
        } else {
          quoted = false;
        }
      } else {
        field += char;
      }
      continue;
    }
    if (char === '"') {
      quoted = true;
    } else if (char === ",") {
      row.push(field);
      field = "";
    } else if (char === "\n" || char === "\r") {
      // `\r\n` : le `\n` qui suit ne doit pas ouvrir une ligne vide de plus.
      if (char === "\r" && csv[i + 1] === "\n") {
        i += 1;
      }
      row.push(field);
      rows.push(row);
      row = [];
      field = "";
    } else {
      field += char;
    }
  }
  if (field !== "" || row.length > 0) {
    row.push(field);
    rows.push(row);
  }
  return rows;
}

export function glossaryFromCsv(csv: string): GlossaryEntry[] {
  const rows = parseRows(csv).filter((row) => row.some((field) => field.trim() !== ""));
  if (rows.length === 0) {
    return [];
  }
  // L'en-tête est reconnu par son premier champ : un fichier écrit à la main peut très
  // bien ne pas en avoir, et sa première ligne est alors une entrée.
  const body = (rows[0]?.[0] ?? "").trim() === GLOSSARY_CSV_HEADER[0] ? rows.slice(1) : rows;

  return body
    .map((row) => row.map((field) => field.trim()))
    .filter((row) => row.length >= REQUIRED && row.slice(0, REQUIRED).every((f) => f !== ""))
    .map((row) => {
      const note = row[4] ?? "";
      return {
        source_term: row[0],
        source_lang: row[1],
        target_term: row[2],
        target_lang: row[3],
        note: note === "" ? null : note,
      } as GlossaryEntry;
    });
}
