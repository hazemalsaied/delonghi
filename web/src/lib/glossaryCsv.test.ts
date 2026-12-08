// Exigence visée : UI-18 — le glossaire d'un profil de traduction s'importe et
// s'exporte en CSV. Le format est fixé ici, pour les deux sens : un en-tête
// `source_term,source_lang,target_term,target_lang,note`, puis une ligne par entrée de
// `GlossaryEntry`. Les deux fonctions sont pures : aucune lecture de fichier, aucun
// réseau (QA-06).
// Ce test n'est pas traçable par `scripts/trace.py` : la traçabilité de UI-18 est
// assurée par `tests/unit/web/test_document_screens.py`.

import { describe, expect, it } from "vitest";

import { glossaryFromCsv, glossaryToCsv, GLOSSARY_CSV_HEADER } from "@/lib/glossaryCsv";
import type { components } from "@/api/schema";

type GlossaryEntry = components["schemas"]["GlossaryEntry"];

const ENTRIES = [
  {
    source_term: "عمران",
    source_lang: "ara",
    target_term: "civilisation",
    target_lang: "fra",
    note: "au sens d'Ibn Khaldoun",
  },
  {
    source_term: "عصبية",
    source_lang: "ara",
    target_term: "esprit de corps",
    target_lang: "fra",
    note: null,
  },
] as unknown as GlossaryEntry[];

describe("glossaryToCsv (UI-18)", () => {
  it("écrit l'en-tête attendu puis une ligne par entrée", () => {
    const lines = glossaryToCsv(ENTRIES).trimEnd().split("\n");
    expect(lines[0]).toBe(GLOSSARY_CSV_HEADER.join(","));
    expect(lines.length).toBe(3);
    expect(lines[1]).toContain("عمران");
    expect(lines[1]).toContain("civilisation");
  });

  it("écrit une note absente comme un champ vide, pas comme « null »", () => {
    const lines = glossaryToCsv(ENTRIES).trimEnd().split("\n");
    expect(lines[2]!).not.toContain("null");
    expect(lines[2]!.endsWith(",")).toBe(true);
  });

  it("protège une valeur qui contient une virgule ou un guillemet", () => {
    const tricky = [
      {
        source_term: 'مُلك, "royauté"',
        source_lang: "ara",
        target_term: "pouvoir",
        target_lang: "fra",
        note: null,
      },
    ] as unknown as GlossaryEntry[];
    // Sans échappement, la ligne porterait une colonne de plus à la relecture.
    expect(glossaryFromCsv(glossaryToCsv(tricky))).toEqual(tricky);
  });

  it("exporte un glossaire vide sans perdre l'en-tête", () => {
    expect(glossaryToCsv([]).trim()).toBe(GLOSSARY_CSV_HEADER.join(","));
  });
});

describe("glossaryFromCsv (UI-18)", () => {
  it("relit ce qu'il a écrit", () => {
    expect(glossaryFromCsv(glossaryToCsv(ENTRIES))).toEqual(ENTRIES);
  });

  it("lit un fichier écrit à la main, avec des fins de ligne Windows et des espaces", () => {
    const csv =
      `${GLOSSARY_CSV_HEADER.join(",")}\r\n` +
      "عمران, ara , civilisation ,fra,au sens d'Ibn Khaldoun\r\n" +
      "\r\n";
    expect(glossaryFromCsv(csv)).toEqual([
      {
        source_term: "عمران",
        source_lang: "ara",
        target_term: "civilisation",
        target_lang: "fra",
        note: "au sens d'Ibn Khaldoun",
      },
    ]);
  });

  it("accepte un fichier sans colonne de note", () => {
    const csv = "source_term,source_lang,target_term,target_lang\nعصبية,ara,esprit de corps,fra\n";
    expect(glossaryFromCsv(csv)).toEqual([
      {
        source_term: "عصبية",
        source_lang: "ara",
        target_term: "esprit de corps",
        target_lang: "fra",
        note: null,
      },
    ]);
  });

  it("ignore une ligne incomplète plutôt que d'inventer une entrée", () => {
    const csv = `${GLOSSARY_CSV_HEADER.join(",")}\nعمران,ara\n`;
    expect(glossaryFromCsv(csv)).toEqual([]);
  });
});
