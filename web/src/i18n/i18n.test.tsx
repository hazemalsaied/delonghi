// Exigence visée : UI-04 — l'interface est en français et l'internationalisation est
// prévue dans le code (fichiers de traduction).
// Non traçable par `scripts/trace.py` : voir `tests/unit/web/test_front_socle.py`.

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { DEFAULT_LOCALE, I18nProvider, useT } from "@/i18n";
import fr from "@/i18n/fr.json";

function Label({ k }: { k: string }) {
  const t = useT();
  return <span data-testid="label">{t(k)}</span>;
}

function renderLabel(k: string) {
  render(
    <I18nProvider>
      <Label k={k} />
    </I18nProvider>,
  );
  return screen.getByTestId("label");
}

// Comportement attendu, choisi et documenté ici : `t(key)` renvoie la chaîne française
// si la clé existe, et **la clé elle-même** sinon. Un libellé manquant est ainsi
// visible à l'écran (« library.title » au lieu d'un blanc), donc repérable en revue,
// sans jamais faire planter le rendu.
describe("useT", () => {
  it("rend la chaîne française de la clé demandée", () => {
    const key = "generated.badge";
    const expected = (fr as Record<string, unknown>)["generated"] as Record<string, string>;
    const label = renderLabel(key);
    expect(label.textContent).toBe(expected["badge"]);
    expect(label.textContent).not.toBe(key);
  });

  it("signale une clé absente en renvoyant la clé plutôt qu'une chaîne vide", () => {
    const label = renderLabel("missing.key.that.does.not.exist");
    expect(label.textContent).toBe("missing.key.that.does.not.exist");
    expect(label.textContent).not.toBe("");
  });

  it("expose le français comme langue par défaut", () => {
    // L'interface est en français (UI-04). Vérifier la langue par défaut elle-même,
    // et non la simple présence de contenu dans fr.json : un fichier de libellés
    // anglais passerait ce second test sans rien dire.
    expect(DEFAULT_LOCALE).toBe("fr");
  });

  it("retombe sur le français quand la langue demandée est inconnue", () => {
    render(
      <I18nProvider locale="xx">
        <Label k="generated.badge" />
      </I18nProvider>,
    );
    const expected = (fr as Record<string, unknown>)["generated"] as Record<string, string>;
    expect(screen.getByTestId("label").textContent).toBe(expected["badge"]);
  });
});
