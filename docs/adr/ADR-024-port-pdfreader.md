# ADR-024 — Port PdfReader et détection de langue heuristique

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-30 |
| Référence | DEC-24 (`SPEC.md` §20) |
| Exigences liées | `ARCH-33`, `ARCH-01`, `P0-03`, `P0-04`, `P0-05`, `P0-06`, `P1-04`, `P4-05` |

## Contexte

Plusieurs étapes lisent le PDF source : P0 (pages, couche texte, signets, métadonnées, chiffrement), P1 (vignettes, OCR basse résolution), P4 (rendu des pages de TDM). Le noyau ne doit pas importer de bibliothèque PDF (ARCH-01, règles du noyau). P0-04 exige les métadonnées XMP, que pypdfium2 n'expose pas. P0-05 exige la langue principale (`fra`, `eng`, `ara`, `und`) sans qu'une méthode soit prévue.

## Décision

- Un port `PdfReader` (ARCH-33) ouvre un PDF à partir de ses octets et expose : nombre de pages, dimensions et texte de chaque page, rendu d'une page en PNG à une résolution donnée, signets (titre, niveau, page cible), dictionnaire Info, paquet XMP brut, détection du chiffrement. Un faux en mémoire l'accompagne (ARCH-30).
- L'adaptateur local et cloud utilise pypdfium2. Le paquet XMP est trouvé en recherchant `<x:xmpmeta` … `</x:xmpmeta>` dans les octets du fichier, méthode prévue par la norme XMP (les flux de métadonnées ne sont en général pas compressés) ; à défaut, seul le dictionnaire Info est disponible.
- La langue principale est détectée par une heuristique sans dépendance : part des lettres arabes, puis fréquence des mots-outils français et anglais ; `und` si l'échantillon est trop court ou ambigu.

## Alternatives écartées

- pypdf en plus de pypdfium2 pour l'XMP compressé : une dépendance et un second lecteur du même fichier pour un cas rare.
- Bibliothèque de détection de langue (lingua-py) : dépendance lourde pour trois langues très distinctes.

## Conséquences

- Les étapes restent testables avec un lecteur factice ; seul l'adaptateur dépend de pypdfium2.
- Un XMP compressé n'est pas lu : le titre retombe sur le dictionnaire Info ou le nom de fichier (NAM-02).
- L'heuristique de langue est vérifiée sur le corpus de référence (tests golden) ; un échec ferait réviser cette décision.
