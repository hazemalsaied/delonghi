# TEI P5 — sous-ensemble ODD de Delonghi

`delonghi.rng` est un schéma [RelaxNG](https://relaxng.org/) écrit et maintenu à la
main, pas compilé depuis un ODD (« One Document Does-it-all ») par l'outillage
officiel TEI (Roma, les feuilles de style `tei-xsl`) : cet outillage nécessite un
environnement Java/XSLT non disponible dans ce dépôt ni dans son pipeline CI.
`SPEC.md` (P13-05) autorise explicitement cette alternative : « un sous-ensemble ODD
documenté dans `schemas/tei/` ». Ce fichier documente exactement ce sous-ensemble.

Le schéma couvre **exactement** ce que
`src/delonghi/core/steps/p13_export/tei_export.py` produit — pas `tei_all`. Toute
extension future de l'export doit étendre `delonghi.rng` en même temps, sous peine
de faire échouer la validation (P13-05, vérifiée par
`delonghi.core.steps.p13_export.tei_export.validate_tei`, qui utilise
`lxml.etree.RelaxNG`, ADR-030).

## Inventaire des éléments et attributs

| Élément | Attributs | Contenu | Exigence |
|---------|-----------|---------|----------|
| `TEI` | `xml:lang` (langue principale du document) | `teiHeader`, `text` | P13-06 |
| `teiHeader` | — | `fileDesc`, `profileDesc` | P13-06 |
| `fileDesc/titleStmt` | — | `title`, `author*`, `respStmt*` | P13-06 |
| `respStmt` | `xml:id` | `resp`, `name` (un par couple `provider`/`model` distinct apparaissant dans les résumés) | P13-07 |
| `fileDesc/publicationStmt` | — | `p` (éditeur, ou « Delonghi » par défaut) | P13-06 |
| `fileDesc/sourceDesc/biblStruct/monogr` | — | `title` (titre original si connu, avec `xml:lang` s'il diffère de la langue principale), `imprint` (`publisher?`, `date?`) | P13-06 |
| `profileDesc/textClass/keywords` | — | `term*` (métadonnées implicites, P10) | P13-06 |
| `profileDesc/langUsage/language` | `ident` | texte (code langue) | P13-06 |
| `text/front` | — | `div*` (nœuds de type `front_matter`, `preface`, `introduction`) | P13-06 |
| `text/body` | — | `div*` (tous les autres nœuds) | P13-06 |
| `text/back` | — | vide (aucun type de nœud n'y correspond encore) | P13-06 |
| `div` | `type` (le `NodeKind` du nœud), `n` (position parmi ses frères), `xml:id` (id du nœud, `/` remplacé par `-`) | `head?`, un `div[@type=summary]?`, puis soit des `div` enfants (nœud interne), soit `pb`/`p`/`note`/`figure`/`table` (nœud feuille) | P13-06 |
| `div[@type=summary]` | `resp?` (référence `#resp-N` vers le `respStmt` du modèle générateur) | `p+` (texte du résumé, P9) | P13-07 |
| `pb` | `n` (page imprimée, résolue via `Book.page_offsets` ; repli sur la page PDF si non résolvable), `facs` (`#p{NNNN}`, page PDF) | vide | P13-06 |
| `p` | — | texte | P13-06 |
| `note` | `type?` (`footnote`) | texte | P13-06 |
| `figure` | — | `figDesc` (texte) | P13-06 |
| `table` | — | `row+` > `cell+` (texte) — le texte markdown déjà produit par l'extraction est placé dans une unique `cell`, pas une grille reconstruite ; simplification documentée, pas une exigence de structure de P13-06 | P13-06 |

## Limites connues (documentées, pas des bogues)

- `back` est toujours vide : aucun `NodeKind` ne correspond aujourd'hui à de la
  matière de fin (bibliographie, index, annexes). À étendre si un futur ticket
  introduit un tel type de nœud.
- `table` ne reconstruit pas une grille de cellules réelle (pas d'usage de
  `ExtractedBlock.table_cells`) : le texte markdown du tableau est placé dans une
  seule cellule. Le schéma l'autorise ainsi délibérément ; une reconstruction plus
  fidèle est possible dans un ticket ultérieur sans changer cette structure minimale
  (il suffirait de produire plusieurs `row`/`cell`).
- `@xml:lang` n'est posé que sur `TEI` (langue principale) et sur le titre original
  en `sourceDesc` quand il diffère de la langue principale — pas sur chaque élément
  de langue différente au sein du corps du texte (hors périmètre pratique de ce
  sous-ensemble).
