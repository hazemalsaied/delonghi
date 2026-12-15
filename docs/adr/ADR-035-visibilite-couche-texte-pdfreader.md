# ADR-035 — Détection de la visibilité de la couche texte (port PdfReader)

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-12-15 |
| Référence | DEC-35 (`SPEC.md` §20) |
| Exigences liées | `ARCH-33`, `P0-03`, `P0-07` |

## Contexte

P0 qualifie un document `native`, `scanned` ou `mixed` (P0-07) d'après la proportion de
pages qui ont une couche texte. Mais `page_text()` (ADR-024) renvoie le texte d'une page
sans dire s'il est **affiché** : un PDF scanné puis passé à l'OCR porte une couche texte
invisible, superposée aux pixels de l'image, et était donc compté comme une page native —
exactement le défaut relevé sur `fr-scanned.pdf` par T-016. De même, une page blanche sans
texte ni image faussait la proportion dans les deux sens selon sa position dans le document.

## Décision

- Le port `PdfDocument` (ARCH-33) gagne une méthode qui dit si la couche texte d'une page
  est rendue visible — en lisant le mode de rendu du texte (`FPDFText_GetTextRenderMode` de
  pypdfium2 : mode 3, ni remplissage ni contour, est la convention d'une couche OCR
  invisible). Une page dont la couche texte exploitable est intégralement en mode invisible
  n'est donc plus comptée comme une page à couche texte native par P0-07.
- Aucune nouvelle méthode n'est nécessaire pour détecter une page blanche : le port expose
  déjà `image_coverage(index)` (P1-04, ADR-024). Une page sans couche texte exploitable et
  sans image couvrant plus de 1 % de sa surface est blanche, et P0-07 l'exclut du calcul.
- `PageDiagnosis` (et le faux en mémoire du port, ARCH-30) gagnent les champs nécessaires à
  cette décision de façon additive ; rien n'est supprimé du contrat existant.

## Alternatives écartées

- Deviner la visibilité depuis la seule présence d'une image de pleine page : ambigu, une
  page nativement composée peut aussi porter une illustration en pleine page (P1-04 compte
  déjà ce cas séparément).
- Un second lecteur PDF dédié à l'inspection des objets texte : `FPDFText_GetTextRenderMode`
  suffit depuis l'API texte déjà utilisée par `page_text()`, sans dépendance supplémentaire.

## Conséquences

- Lève les trois `xfail` de `tests/golden/test_p0_corpus.py` identifiés par T-016, sans
  modifier le corpus ni truquer son contenu.
- Seul l'adaptateur pypdfium2 (`Pypdfium2Reader`) dépend de l'API de mode de rendu ; le
  noyau continue de ne parler qu'au port.
- Un document dont l'OCR produit un mode de rendu différent de 3 (rare, hors convention)
  resterait mal classé ; à surveiller si un tel cas apparaît dans un corpus futur.
