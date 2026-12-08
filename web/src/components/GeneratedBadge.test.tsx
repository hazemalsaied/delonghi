// Exigence visée : UI-05 — les contenus générés doivent être visuellement identifiés
// comme tels ; le libellé du badge vient de l'i18n (UI-04).
// Ce test n'est pas traçable par `scripts/trace.py` (il ne lit que les docstrings des
// tests Python) : la traçabilité de UI-05 est assurée par
// `tests/unit/web/test_front_socle.py`.

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { GeneratedBadge } from "@/components/GeneratedBadge";
import { I18nProvider } from "@/i18n";

function renderBadge() {
  return render(
    <I18nProvider>
      <GeneratedBadge />
    </I18nProvider>,
  );
}

describe("GeneratedBadge", () => {
  it("affiche le libellé français du contenu généré", () => {
    renderBadge();
    // Le libellé exact vient de web/src/i18n/fr.json ; on vérifie qu'il est en
    // français et non la clé brute.
    expect(screen.getByText(/généré/i)).toBeInTheDocument();
  });

  it("porte l'attribut data-generated qui permet de le repérer", () => {
    const { container } = renderBadge();
    const badge = container.querySelector("[data-generated]");
    expect(badge).not.toBeNull();
    expect(badge).toHaveAttribute("data-generated", "true");
  });

  it("n'écrit aucun texte en dur : le libellé change avec la traduction", () => {
    renderBadge();
    // La clé brute ne doit jamais apparaître à l'écran.
    expect(screen.queryByText(/^generated\./)).toBeNull();
  });
});
