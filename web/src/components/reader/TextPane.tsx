/**
 * Panneau de droite du lecteur (UI-12) : le contenu **extrait** de la page courante,
 * c'est-à-dire la ligne de `05_extract/pages.jsonl` dont l'`index` est cette page,
 * suivie des éléments de cette page (UI-23).
 *
 * Comme `PdfPane`, il reçoit la page courante au lieu de la détenir : les deux
 * panneaux lisent la même valeur, c'est ce qui les garde synchronisés.
 *
 * Le texte du document passe par `Text` (NFR-ML-04) : une page arabe s'affiche de
 * droite à gauche sans que l'interface française change de sens.
 */

import type { components } from "@/api/artifacts";
import { Text } from "@/components/Text";
import { PageElements, type PageElement } from "@/components/reader/PageElements";
import { useT } from "@/i18n";

type PageText = components["schemas"]["PageText"];

type TextPaneProps = {
  pages: PageText[];
  page: number;
  urlFor?: (path: string) => string | undefined;
  className?: string;
};

export function TextPane({ pages, page, urlFor, className }: TextPaneProps) {
  const t = useT();
  const current = pages.find((candidate) => candidate.index === page);

  return (
    <div data-text-page={page} className={className}>
      {current === undefined ? (
        <Text className="text-muted-foreground">{t("reader.pageNotExtracted")}</Text>
      ) : (
        <div className="space-y-4">
          <Text className="whitespace-pre-wrap leading-relaxed">{current.text}</Text>
          <PageElements elements={(current.elements ?? []) as PageElement[]} urlFor={urlFor} />
        </div>
      )}
    </div>
  );
}
