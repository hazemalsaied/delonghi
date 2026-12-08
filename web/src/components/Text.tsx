/**
 * Conteneur de tout texte venu du document (NFR-ML-04).
 *
 * `dir="auto"` laisse le navigateur déduire le sens d'écriture du premier caractère
 * fort de **chaque** conteneur : un titre arabe s'affiche de droite à gauche même au
 * milieu d'une interface française, et un paragraphe mêlant arabe et latin reste
 * lisible. C'est pour cette raison que le texte du document ne passe jamais par un
 * `<div>` nu : l'attribut doit être porté au plus près du texte, pas par un ancêtre
 * lointain dont la direction serait déduite d'un libellé français.
 */

import type { ElementType, ReactNode } from "react";

type TextProps = {
  children: ReactNode;
  as?: ElementType;
  className?: string;
};

export function Text({ children, as, className }: TextProps) {
  const Component = as ?? "div";
  return (
    <Component dir="auto" className={className}>
      {children}
    </Component>
  );
}
