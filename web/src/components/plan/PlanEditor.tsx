/**
 * Éditeur du plan de résumés (UI-16) : fusion, scission, renommage, validation.
 *
 * **Un plan révisé à la main est refusé, pas réparé.** `check_and_correct` reconstruit un
 * plan déterministe quand P8 reçoit une mauvaise réponse d'un modèle — ce qui est juste
 * pour un modèle et faux pour une personne : cela jetterait silencieusement les fusions
 * qu'elle vient de faire. Le serveur répond donc `INVALID_SUMMARY_PLAN`, et ce code doit
 * être **affiché**.
 *
 * C'est pourquoi l'éditeur vérifie lui-même l'invariant qu'il peut vérifier : une unité
 * ne regroupe que des nœuds **consécutifs** (P8-05 a). Envoyer une fusion de deux unités
 * éloignées ferait refuser tout le plan ; autant la refuser ici, en disant pourquoi,
 * plutôt que de faire perdre le reste du travail.
 *
 * **La scission ne coupe qu'entre deux nœuds.** P8-06 permet aussi de couper *dans* un
 * nœud, aux frontières de ses paragraphes, par `char_start`/`char_end` — que l'interface
 * ne peut pas calculer, ces frontières n'étant pas exposées. Une unité d'un seul nœud
 * n'offre donc pas de scission, plutôt qu'une scission qui produirait des bornes fausses.
 *
 * Les `tokens` affichés sont recalculés à chaque opération. Le serveur les recompte de
 * toute façon depuis la structure, mais un total faux serait montré à l'humain **avant**
 * qu'il décide, c'est-à-dire au seul moment où il compte.
 */

import { useState } from "react";

import type { components } from "@/api/schema";
import { GeneratedBadge } from "@/components/GeneratedBadge";
import { Text } from "@/components/Text";
import { Button } from "@/components/ui/button";
import { useT } from "@/i18n";

type PlanInput = components["schemas"]["PlanInput"];
type SummaryPlan = components["schemas"]["SummaryPlan"];
type SummaryUnit = components["schemas"]["SummaryUnit"];

type PlanEditorProps = {
  plan: SummaryPlan;
  /** Le refus du serveur, s'il y en a eu un (`INVALID_SUMMARY_PLAN`, API-05). */
  error?: Error | null;
  onSave: (plan: PlanInput) => void;
};

/** Un identifiant libre, dérivé de celui de l'unité coupée et jamais déjà pris. */
function freshId(base: string, taken: Set<string>): string {
  let candidate = `${base}-2`;
  let suffix = 2;
  while (taken.has(candidate)) {
    suffix += 1;
    candidate = `${base}-${suffix}`;
  }
  return candidate;
}

export function PlanEditor({ plan, error, onSave }: PlanEditorProps) {
  const t = useT();
  const [units, setUnits] = useState<SummaryUnit[]>(() => [...(plan.units ?? [])]);
  const [selected, setSelected] = useState<string[]>([]);
  const [localError, setLocalError] = useState<string | null>(null);

  /**
   * Resynchronisation sur le plan reçu quand le serveur l'a **reconstruit**.
   *
   * Corriger la table des matières relance P7 et P8 (SEQ-06) : le plan change, et
   * TanStack Query le recharge en arrière-plan sans démonter ce composant. Un état figé
   * au premier rendu continuerait d'afficher les unités d'avant la relance, et
   * « Enregistrer » les réécrirait par-dessus le plan reconstruit — avec la provenance
   * `manual`, donc à l'abri de toute passe automatique ultérieure (GEN-15). L'annulation
   * serait silencieuse, ce qui est exactement ce que la revue doit empêcher.
   *
   * La comparaison porte sur le **contenu** et non sur l'identité de l'objet : un refetch
   * de fond renvoie un nouveau tableau au contenu identique, et écarter la saisie à ce
   * moment-là effacerait ce que l'utilisateur est en train de taper.
   */
  const signature = JSON.stringify(plan.units ?? []);
  const [known, setKnown] = useState(signature);
  const [reloaded, setReloaded] = useState(false);
  if (known !== signature) {
    setKnown(signature);
    setUnits([...(plan.units ?? [])]);
    setSelected([]);
    setLocalError(null);
    // Dit à l'utilisateur pourquoi son édition a disparu : la perdre sans explication
    // ferait croire à une panne, et refaire les fusions à l'identique.
    setReloaded(true);
  }

  // Écrits en clair, comme les statuts de TDM : la garde d'UI-04 lit les appels
  // littéraux à `t("…")`, et un gabarit rendrait ces libellés invisibles pour elle.
  const strategyLabels: Record<string, string> = {
    "chapters": t("plan.strategies.chapters"),
    "aggregate_small_chapters": t("plan.strategies.aggregateSmallChapters"),
    "aggregate_sections": t("plan.strategies.aggregateSections"),
    "split_large_chapters": t("plan.strategies.splitLargeChapters"),
    "mixed": t("plan.strategies.mixed"),
    "single": t("plan.strategies.single"),
  };
  const levelLabels: Record<string, string> = {
    "unit": t("plan.levels.unit"),
    "part": t("plan.levels.part"),
    "book": t("plan.levels.book"),
  };

  const toggle = (id: string) =>
    setSelected((previous) =>
      previous.includes(id) ? previous.filter((item) => item !== id) : [...previous, id],
    );

  const rename = (id: string, title: string) =>
    setUnits((previous) => previous.map((unit) => (unit.id === id ? { ...unit, title } : unit)));

  const merge = () => {
    setLocalError(null);
    if (selected.length < 2) {
      // Une seule unité ne se fusionne pas avec elle-même : ne rien faire est plus clair
      // qu'un message pour une action qui n'a pas de sens.
      return;
    }
    const indexes = selected
      .map((id) => units.findIndex((unit) => unit.id === id))
      .filter((index) => index >= 0)
      .sort((a, b) => a - b);
    const consecutive = indexes.every(
      (index, position) => position === 0 || index === indexes[position - 1]! + 1,
    );
    if (!consecutive) {
      setLocalError(t("plan.errors.notConsecutive"));
      return;
    }

    const group = indexes.map((index) => units[index]!);
    // P8-06 : une unité `split` est un morceau d'un nœud surdimensionné, et plusieurs
    // morceaux partagent le **même** nœud. Les fusionner fabriquerait un `aggregate`
    // couvrant deux fois ce nœud, ce qui viole P8-05 (c) et fait refuser *tout* le plan
    // (`_is_contiguous_same_part`). Le composant vérifie ce qu'il peut vérifier.
    if (group.some((unit) => unit.kind === "split")) {
      setLocalError(t("plan.errors.splitUnit"));
      return;
    }
    const nodes = group.flatMap((unit) => unit.nodes);
    if (new Set(nodes).size !== nodes.length) {
      setLocalError(t("plan.errors.duplicateNode"));
      return;
    }
    const first = indexes[0]!;
    const merged: SummaryUnit = {
      ...group[0]!,
      // L'unité fusionnée prend la place de la première : l'ordre du plan est celui du
      // document, et une unité ne couvre que des nœuds consécutifs (P8-05 a).
      id: group[0]!.id,
      kind: "aggregate",
      title: group.map((unit) => unit.title).join(" · "),
      nodes,
      tokens: group.reduce((total, unit) => total + unit.tokens, 0),
      rationale: group.map((unit) => unit.rationale).join(" "),
      // Un `aggregate` n'est le morceau de personne : garder le `parent_unit` de la
      // première unité en ferait une unité `split` qui n'en est pas une.
      parent_unit: null,
      char_start: null,
      char_end: null,
    };
    setUnits([...units.slice(0, first), merged, ...units.slice(indexes.at(-1)! + 1)]);
    setSelected([]);
  };

  /** Coupe l'unité qui contient `nodeId`, **avant** ce nœud (P8-06, entre nœuds). */
  const splitAt = (nodeId: string) => {
    setLocalError(null);
    const index = units.findIndex((unit) => unit.nodes.includes(nodeId));
    if (index < 0) {
      return;
    }
    const unit = units[index]!;
    const cut = unit.nodes.indexOf(nodeId);
    if (cut <= 0) {
      // Couper avant le premier nœud produirait une unité vide, qui ne couvre rien.
      return;
    }
    const taken = new Set(units.map((item) => item.id));
    // Le total est conservé : chaque nœud résumable reste couvert exactement une fois
    // (P8-05 c), donc la somme des deux moitiés doit valoir celle de l'unité d'origine.
    const head = Math.round((unit.tokens * cut) / unit.nodes.length);
    const parts: SummaryUnit[] = [
      {
        ...unit,
        nodes: unit.nodes.slice(0, cut),
        tokens: head,
        kind: cut > 1 ? "aggregate" : "node",
      },
      {
        ...unit,
        id: freshId(unit.id, taken),
        nodes: unit.nodes.slice(cut),
        tokens: unit.tokens - head,
        kind: unit.nodes.length - cut > 1 ? "aggregate" : "node",
      },
    ];
    setUnits([...units.slice(0, index), ...parts, ...units.slice(index + 1)]);
    setSelected([]);
  };

  const save = () =>
    // Ni `source`, ni `corrected`, ni `generated_by` : la provenance `manual` est posée
    // par la route, et c'est elle qui protège la révision d'une prochaine passe
    // automatique (GEN-15).
    onSave({
      strategy: plan.strategy,
      rationale: plan.rationale,
      units,
      levels: plan.levels ?? [],
    } as PlanInput);

  const shown = localError ?? (error === null || error === undefined ? null : error.message);

  return (
    <section className="space-y-4 p-4">
      <header className="flex flex-wrap items-center gap-3">
        <Text as="h2" className="text-sm font-semibold">
          {t("plan.title")}
        </Text>
        <GeneratedBadge />
        <span data-plan-strategy={plan.strategy} className="text-xs text-muted-foreground">
          {`${t("plan.strategy")} ${strategyLabels[plan.strategy] ?? plan.strategy}`}
        </span>
        <span className="flex gap-1 text-xs text-muted-foreground">
          {(plan.levels ?? []).map((level) => (
            <span key={level} data-plan-level={level}>
              {levelLabels[level] ?? level}
            </span>
          ))}
        </span>
      </header>

      <Text className="text-xs text-muted-foreground">{plan.rationale}</Text>

      {reloaded ? (
        <div data-plan-reloaded role="status">
          <Text className="text-sm text-muted-foreground">{t("plan.reloaded")}</Text>
        </div>
      ) : null}

      {shown === null ? null : (
        <div data-plan-error role="alert">
          <Text className="text-sm text-destructive">{shown}</Text>
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        <Button data-plan-merge variant="outline" onClick={merge}>
          {t("plan.merge")}
        </Button>
        {/* La scission se demande sur un nœud précis (`data-plan-split-at`) : ce repère
            nomme l'action pour que l'écran dise de quoi il s'agit. */}
        <span data-plan-split className="text-xs text-muted-foreground">
          {t("plan.splitHint")}
        </span>
      </div>

      <ul className="space-y-3">
        {units.map((unit) => (
          <li
            key={unit.id}
            data-plan-unit={unit.id}
            data-plan-tokens={unit.tokens}
            className="space-y-2 rounded-md border border-border p-3"
          >
            <div className="flex flex-wrap items-center gap-2">
              <Button
                data-plan-select={unit.id}
                variant="outline"
                aria-pressed={selected.includes(unit.id)}
                onClick={() => toggle(unit.id)}
              >
                {selected.includes(unit.id) ? t("plan.deselect") : t("plan.select")}
              </Button>
              <Text className="text-xs text-muted-foreground">
                {`${t("plan.tokens")} ${unit.tokens}`}
              </Text>
            </div>

            <label className="flex flex-col gap-1 text-xs">
              <span className="text-muted-foreground">{t("plan.unitTitle")}</span>
              <input
                data-plan-title={unit.id}
                dir="auto"
                value={unit.title}
                onChange={(event) => rename(unit.id, event.target.value)}
                className="rounded-md border border-border bg-background px-2 py-1 text-sm"
              />
            </label>

            <ul className="flex flex-wrap gap-2">
              {unit.nodes.map((nodeId, position) => (
                <li key={nodeId} data-plan-node={nodeId} className="flex items-center gap-1">
                  <Text className="rounded bg-muted px-1 text-xs">{nodeId}</Text>
                  {/* Jamais avant le premier nœud, et jamais sur une unité d'un seul
                      nœud : les deux produiraient une unité qui ne couvre rien. */}
                  {position === 0 || unit.nodes.length < 2 ? null : (
                    <Button
                      data-plan-split-at={nodeId}
                      variant="outline"
                      onClick={() => splitAt(nodeId)}
                    >
                      {t("plan.splitHere")}
                    </Button>
                  )}
                </li>
              ))}
            </ul>

            <Text className="text-xs text-muted-foreground">{unit.rationale}</Text>
          </li>
        ))}
      </ul>

      <Button data-plan-save onClick={save}>
        {t("plan.save")}
      </Button>
    </section>
  );
}
