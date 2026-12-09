# ADR-034 — Statut d'un job dérivé des statuts de ses étapes

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-12-09 |
| Référence | DEC-34 (`SPEC.md` §20) |
| Exigences liées | `SEQ-14`, `SEQ-15`, `STEP-05`, `SCH-03`, `SEQ-12` |

## Contexte

`IngestionJob.status` était posé à `pending` à la création et n'était ensuite transitionné
nulle part : la route que le §12 décrit comme « Statut d'un job et de ses étapes »
répondait `pending` pour des documents terminés depuis des semaines, et
`StateStore.list_jobs(status=…)` — avec sa colonne indexée dans l'adaptateur local — ne
pouvait que tout renvoyer ou rien. Les tests de contrat du filtre passaient parce qu'ils
fabriquaient eux-mêmes des jobs `running` et `done`, états que le système ne produisait
jamais : ils validaient une fiction (T-056).

Deux sources d'avancement coexistaient déjà sans se parler : les statuts *par étape*,
corrects et tenus par l'orchestrateur (STEP-05), et `Book.state`, correct lui aussi et
tenu par la machine à états du document (SEQ-12). Le statut au niveau du job, lui, était
le seul à être faux — et le seul que l'API exposait comme synthèse.

## Décision

Le statut d'un job est **dérivé**, par une seule fonction du noyau
(`src/delonghi/core/job_status.py`), des statuts des étapes de sa séquence courante. Il
n'est pas maintenu par des transitions qui lui seraient propres.

- La dérivation suit l'ordre de priorité de SEQ-14 : `failed`, puis `running`, puis
  `scheduled`, puis `done`, puis `pending`. Un échec domine, parce que c'est ce que
  quelqu'un cherche et que les étapes suivantes ne s'exécuteront pas de toute façon.
- Seule la **séquence courante** est regardée. Un job qui a fini A et est entré en B a
  toutes ses étapes de A `done` et rien de B commencé : annoncer `done` annoncerait une
  génération qui n'a pas produit une ligne.
- Une étape `skipped` (§5.2 : P4 et P6 pour un article) ou `review` (§5.1 : terminée, en
  attente de validation humaine) ne retient pas le job. Un job dont toutes les étapes
  sont `skipped` vaut `done` : il n'y a rien à faire, et `pending` à vie est précisément
  le défaut corrigé ici.
- Un job dont la séquence A est terminée vaut `done` **même si le document attend une
  validation humaine** : la machine a fini son travail, et c'est `Book.state`
  (`awaiting_validation`, SEQ-02) qui dit qu'un humain doit agir. L'écran de suivi
  (T-049) affiche les deux côte à côte, pour cette raison.
- La valeur enregistrée dans `StateStore` est **rafraîchie à chaque écriture du job** par
  le noyau (`with_status`), de sorte que `list_jobs(status=…)` et sa colonne indexée
  gardent un sens. C'est un cache, jamais une seconde source : tout lecteur dérive, et
  une valeur enregistrée périmée ne peut donc pas mentir.

## Alternatives écartées

- **Transitionner le statut dans `SequenceRunner`** (`running` au démarrage d'une
  séquence, `done` à son terme, `failed` sur échec, `scheduled` sur report) : c'était le
  candidat naturel, puisqu'il écrit déjà `job.sequence` et persiste le job. Écartée
  parce qu'elle crée un second endroit qui enregistre le même avancement que les étapes
  — donc un second endroit pour le contredire, et le défaut d'origine est exactement une
  divergence de ce genre. Les relances d'étape hors séquence (STEP-09, P11-07) auraient
  en plus demandé d'y repasser à la main.
- **Ne rien stocker du tout et dériver uniquement à la lecture** : supprime tout risque
  de divergence, mais coûte le filtre `list_jobs(status=…)` et sa colonne indexée, dont
  le tableau de bord (UI) et la reprise des étapes différées (SCH-05) ont besoin pour ne
  pas parcourir tous les jobs. La valeur stockée comme cache garde les deux propriétés.
- **Aligner `Book.state` et le statut du job sur une même échelle** : écartée parce que
  les deux ne disent pas la même chose. `awaiting_validation` est un état du document qui
  attend un humain ; le job, lui, a fini. Les confondre rendrait l'un ou l'autre faux.

## Conséquences

- `GET /jobs/{id}` répond un statut vrai, et `list_jobs(status=…)` filtre sur des états
  que le système produit réellement. Les tests de contrat du filtre cessent de fabriquer
  des états impossibles.
- Le statut du job et `Book.state` ne peuvent plus se contredire : ils dérivent chacun
  d'une source unique et distincte, et le cas « A terminée, document en attente de
  validation » est tranché explicitement.
- À surveiller : tout nouveau lecteur du champ doit passer par `job_status()` et non lire
  `job.status`, et toute nouvelle écriture du job par `with_status()`. C'est la seule
  discipline qui tient le cache honnête ; un oubli ne casse rien tout de suite, mais
  réintroduit silencieusement une valeur périmée dans le filtre.
- À surveiller aussi : la dérivation ne traite pas encore `review` comme terminé, alors
  que SEQ-14 l'exige depuis la v1.19.0 ; T-065 aligne le code et traite le défaut
  connexe de STEP-06 (une dépendance `review` bloque l'étape suivante).
