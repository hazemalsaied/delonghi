/**
 * UI-05 : tout contenu produit par un modèle est visuellement identifié comme tel.
 *
 * `data-generated="true"` double le repère visuel d'un repère lisible par une machine :
 * les tests de rendu et une inspection du DOM peuvent vérifier qu'aucun contenu généré
 * n'est présenté comme une donnée du document.
 */

import { Sparkles } from "lucide-react";
import type { ComponentProps } from "react";

import { Badge } from "@/components/ui/badge";
import { useT } from "@/i18n";
import { cn } from "@/lib/utils";

type GeneratedBadgeProps = Omit<ComponentProps<typeof Badge>, "children">;

export function GeneratedBadge({ className, ...props }: GeneratedBadgeProps) {
  const t = useT();
  return (
    <Badge
      data-generated="true"
      variant="secondary"
      title={t("generated.hint")}
      className={cn("gap-1", className)}
      dir="auto"
      {...props}
    >
      <Sparkles aria-hidden="true" className="size-3" />
      {t("generated.badge")}
    </Badge>
  );
}
