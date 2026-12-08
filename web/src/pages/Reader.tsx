/**
 * Lecteur (UI-12) : le PDF original et le contenu extrait côte à côte, synchronisés
 * par page, avec le panneau latéral du document.
 *
 * **Un seul état de page courante**, détenu ici et passé aux deux panneaux : c'est ce
 * qui garantit la synchronisation de l'exigence. Si chaque panneau tenait son propre
 * numéro de page, les deux dériveraient dès le premier clic et rien, dans le code, ne
 * dirait qu'ils devraient s'accorder.
 *
 * La page reçoit ses données en props : c'est `routes.tsx` qui les charge. Un écran
 * qui appellerait l'API lui-même ne pourrait plus être alimenté par les JSON statiques
 * de démonstration (UI-03), que T-051 ajoutera.
 */

import { useState } from "react";

import type { components as artifacts } from "@/api/artifacts";
import type { components } from "@/api/schema";
import { Text } from "@/components/Text";
import { PdfPane } from "@/components/reader/PdfPane";
import { SidePanel } from "@/components/reader/SidePanel";
import { TextPane } from "@/components/reader/TextPane";
import { Button } from "@/components/ui/button";
import { useT } from "@/i18n";

type Book = components["schemas"]["Book"];
type PageText = artifacts["schemas"]["PageText"];
type Chunk = artifacts["schemas"]["Chunk"];

type ReaderProps = {
  book: Book;
  pages: PageText[];
  pdfUrl: string;
  chunks: Chunk[];
  urlFor?: (path: string) => string | undefined;
};

export function Reader({ book, pages, pdfUrl, chunks, urlFor }: ReaderProps) {
  const t = useT();
  const [page, setPage] = useState(1);

  // Le nombre de pages du document fait foi ; l'extraction peut en couvrir moins (une
  // tranche en cours, une page illisible), et le PDF reste consultable en entier.
  const lastPage = Math.max(book.page_count ?? pages.length, 1);
  const goTo = (target: number) => setPage(Math.min(Math.max(target, 1), lastPage));

  return (
    <div className="flex h-full flex-col gap-3 p-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <Text as="h1" className="text-lg font-semibold">
          {(book.metadata_explicit ?? {})["title"]?.value === undefined
            ? book.original_filename
            : String((book.metadata_explicit ?? {})["title"]?.value)}
        </Text>
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            data-page-prev
            disabled={page <= 1}
            onClick={() => goTo(page - 1)}
          >
            {t("reader.previousPage")}
          </Button>
          <span className="text-sm text-muted-foreground">
            {page}
            {" / "}
            {lastPage}
          </span>
          <Button
            variant="outline"
            size="sm"
            data-page-next
            disabled={page >= lastPage}
            onClick={() => goTo(page + 1)}
          >
            {t("reader.nextPage")}
          </Button>
        </div>
      </header>

      <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[1fr_1fr_20rem]">
        <PdfPane url={pdfUrl} page={page} className="min-h-0 overflow-auto rounded-md border border-border" />
        <TextPane
          pages={pages}
          page={page}
          urlFor={urlFor}
          className="min-h-0 overflow-auto rounded-md border border-border p-3"
        />
        <SidePanel
          book={book}
          chunks={chunks}
          onPageSelected={goTo}
          className="min-h-0 rounded-md border border-border p-3"
        />
      </div>
    </div>
  );
}
