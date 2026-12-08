// Exigence visée : NFR-ML-04 — le front doit afficher le contenu arabe de droite à
// gauche (`dir="auto"`), y compris dans les contenus mêlant plusieurs écritures.
// `dir="auto"` laisse le navigateur déduire le sens d'écriture du premier caractère
// fort de *chaque* conteneur : c'est pour cela que le texte du document passe toujours
// par ce composant, et jamais par un `<div>` nu.
// Ce test n'est pas traçable par `scripts/trace.py` (il ne lit que les docstrings des
// tests Python) : la traçabilité de NFR-ML-04 est assurée par
// `tests/unit/web/test_reader.py`.

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Text } from "@/components/Text";

const ARABIC = "الفصل الأول: في أصل الكلام";
const MIXED = "Le terme الكلام (kalām) désigne la parole.";

describe("Text", () => {
  it('porte dir="auto" sur son conteneur', () => {
    const { container } = render(<Text>Un paragraphe en français.</Text>);
    const element = container.firstElementChild;
    expect(element).not.toBeNull();
    expect(element).toHaveAttribute("dir", "auto");
  });

  it("rend un texte arabe sans perte", () => {
    render(<Text>{ARABIC}</Text>);
    expect(screen.getByText(ARABIC)).toHaveAttribute("dir", "auto");
  });

  it("rend un texte mêlant arabe et latin sans perte", () => {
    render(<Text>{MIXED}</Text>);
    // Le texte mixte est rendu tel quel : ni tronqué au changement d'écriture, ni
    // réordonné par le composant (c'est au navigateur de le faire à l'affichage).
    const element = screen.getByText(MIXED);
    expect(element.textContent).toBe(MIXED);
    expect(element).toHaveAttribute("dir", "auto");
  });

  it("accepte une balise et des classes sans perdre la direction", () => {
    // Un titre, une légende et un paragraphe n'ont pas la même balise : le composant
    // doit rester un conteneur de texte quel que soit l'élément rendu.
    const { container } = render(
      <Text as="h2" className="text-lg">
        {ARABIC}
      </Text>,
    );
    const element = container.firstElementChild;
    expect(element?.tagName).toBe("H2");
    expect(element).toHaveAttribute("dir", "auto");
    expect(element?.className).toContain("text-lg");
  });
});
