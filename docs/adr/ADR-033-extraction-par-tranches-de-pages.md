# ADR-033 — Extraction de P5 par tranches de pages

| Champ | Valeur |
|-------|--------|
| Statut | Proposée |
| Date | 2026-12-09 |
| Référence | DEC-33 (`SPEC.md` §20) — **ligne à ajouter par `/spec-change`** |
| Exigences liées | `ARCH-43`, `ARCH-35`, `P5-01`, `P5-02`, `STEP-03`, `STEP-07` |

> **Statut « Proposée » et non « Acceptée »** : la ligne DEC-33 du §20 de `SPEC.md` n'est
> pas écrite, parce que `SPEC.md` ne se modifie que par `/spec-change`, lancé par l'humain.
> Le code de T-054 est livré et testé ; cet ADR est à accepter avec cette ligne.

## Contexte

ARCH-43 (un « PEUT ») autorise P5 à traiter un document de plus de 300 pages par tranches
de pages. Une extraction Docling en une passe tient toute l'analyse de mise en page du
document en mémoire : c'est ce qui fait sortir le worker de la sienne sur un livre long.

Le port `Extractor` d'[ADR-027](ADR-027-port-extractor.md) n'exposait que
`extract(pdf, mode, languages)` : aucune plage de pages. Deux montages étaient possibles,
et le ticket T-054 demandait de trancher, le contrat du port changeant dans un cas.

## Décision

1. **La plage de pages entre dans le port** (`ARCH-35`) :
   `extract(data, *, mode, languages, page_range: tuple[int, int] | None = None)`, bornes
   1-basées et inclusives, `None` pour tout le document. Le découpage — un seuil, une
   fusion, une numérotation — est une règle métier : il appartient au noyau, où il est
   éprouvable sur le faux. Le laisser à l'adaptateur aurait mis une règle du domaine hors
   de portée des tests du noyau, et rendu le comportement dépendant de l'adaptateur
   choisi.

2. **Les pages reviennent avec leur numérotation du document**, quelle que soit la plage.
   C'est ce que fait le `page_range` de Docling lui-même, et la fusion des tranches est
   alors une simple concaténation. Numéroter chaque tranche à partir de 1 aurait obligé
   l'adaptateur à renuméroter vers le relatif puis le noyau vers l'absolu : deux
   transformations qui s'annulent, dont le seul produit est une classe de défauts de
   décalage aux jointures. On supprime la classe de défauts au lieu de la tester.

3. **Le seuil est aussi la taille d'une tranche** : `steps.extract.max_pages_per_slice`,
   300 par défaut. ARCH-43 nomme 300 pages et ne dit rien de la taille des tranches ; un
   seul réglage suffit donc, et un second demanderait d'être expliqué. Un document **au**
   seuil reste extrait en une passe, sans plage : un document court ne paie pas un
   mécanisme dont il n'a pas besoin.

4. **L'échec d'une tranche fait échouer l'étape** (STEP-07), sans reprise à la tranche
   fautive. Les tranches sont fusionnées en mémoire puis écrites **en une fois** : après un
   échec, il ne reste donc aucun artefact, plutôt qu'un `pages.jsonl` tronqué à la jointure
   que les étapes suivantes liraient comme un document complet amputé de sa fin. Reprendre
   demanderait de persister un état partiel entre les tranches, que l'idempotence de
   STEP-03 ne prévoit pas ; une réexécution repart de la première tranche.

5. **Le nombre de pages vient du PDF** (`PdfDocument.page_count`, port `PdfReader`), et non
   du `diagnosis.json` de P0 : le PDF en est la source de vérité, et P5 ne lit l'artefact
   de P0 que pour le repli vision. Le document est ouvert une fois, avant l'extraction, et
   sert ensuite aux images de pages et aux éléments.

## Alternatives écartées

- **L'adaptateur découpe seul, port inchangé** : garderait ADR-027 intact, mais placerait le
  seuil et la fusion hors du noyau, donc hors des tests du noyau, et chaque adaptateur
  pourrait découper autrement.
- **Numérotation relative à la tranche** : « naturelle » pour un extracteur isolé, mais
  contraire à ce que fait Docling, et génératrice de décalages aux jointures (voir
  décision 2).
- **Reprise à la tranche fautive** (cache de tranches) : économiserait les tranches déjà
  extraites d'un document long en échec tardif, au prix d'un état partiel persisté qui
  contredirait STEP-03 et d'une invalidation à écrire. À reconsidérer si le coût d'une
  réextraction complète devient mesurable.
- **Découper toujours**, sans seuil : ferait payer plusieurs appels à un document de trois
  pages, pour rien.

## Conséquences

- ADR-027 reste en vigueur ; sa signature du port est étendue par le présent ADR.
- `FakeExtractor` accepte la plage et rend les pages du document demandées (ARCH-30).
- `DoclingExtractor` transmet la plage à `converter.convert(..., page_range=…)`.
- Le monde de test de P5 doit porter un PDF du bon nombre de pages : un faux d'une page
  pour un document de 320 ferait tenir n'importe quel document en une tranche, et un test
  d'échec de tranche passerait sans qu'aucune tranche existe.
- ARCH-43 étant un « PEUT », aucune valeur ne désactive le découpage aujourd'hui : un
  réglage sentinelle (`max_pages_per_slice` très grand) suffit à l'éviter, sans exigence
  nouvelle.
- À surveiller : le coût mémoire réel par tranche n'est pas mesuré ici (le faux n'extrait
  rien). La valeur 300 vient d'ARCH-43, pas d'une mesure.
