/**
 * Routes de l'application (UI-11, UI-12) : la bibliothèque et le lecteur sont deux
 * écrans adressables, ce qui rend l'URL d'un lecteur partageable.
 *
 * C'est ici — et non dans les écrans — que les données sont chargées : un écran reste
 * une fonction de ses props, et c'est ce qui permettra à T-051 de servir les documents
 * de démonstration depuis des JSON statiques, sans appel à l'API (UI-03).
 */

import type { ReactNode } from "react";
import { Navigate, Route, Routes, useParams } from "react-router-dom";

import { useBook, useBooks, useReaderArtifacts } from "@/api/books";
import { Text } from "@/components/Text";
import { useT } from "@/i18n";
import { Library } from "@/pages/Library";
import { Reader } from "@/pages/Reader";

function Status({ children }: { children: ReactNode }) {
  return <Text className="p-4 text-sm text-muted-foreground">{children}</Text>;
}

function LibraryRoute() {
  const t = useT();
  const { data, isPending, isError } = useBooks();

  if (isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (isError || data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  return <Library books={data} />;
}

function ReaderRoute() {
  const t = useT();
  const { slug = "" } = useParams();
  const book = useBook(slug);
  // Les artefacts dépendent de `current_version` : ils attendent le document.
  const artifacts = useReaderArtifacts(book.data);

  if (book.isPending || artifacts.isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (book.isError || book.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  if (artifacts.isError || artifacts.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  if (artifacts.data.pdfUrl === undefined) {
    // Le PDF source est écrit par P0 : son absence veut dire que l'ingestion n'a pas
    // abouti, pas que le lecteur est cassé.
    return <Status>{t("reader.noSource")}</Status>;
  }

  return (
    <Reader
      book={book.data}
      pages={artifacts.data.pages}
      pdfUrl={artifacts.data.pdfUrl}
      chunks={artifacts.data.chunks}
      urlFor={artifacts.data.urlFor}
    />
  );
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/library" replace />} />
      <Route path="/library" element={<LibraryRoute />} />
      <Route path="/books/:slug" element={<ReaderRoute />} />
    </Routes>
  );
}
