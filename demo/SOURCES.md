# Documents de démonstration (OPEN-03)

Trois documents du domaine public : un français, un anglais, un arabe. Ils sont ingérés par le pipeline comme tout document, puis marqués `is_demo` par un `admin` avec `rights_level: public_domain` (NFR-30). `scripts/build_demo.py` les exporte en JSON statiques dans `web/public/demo/` (UI-03, ADR-014).

Les PDF sont rangés dans `sources/` et ne sont pas versionnés (`.gitignore`). Seul ce fichier l'est.

## Convention de nommage

`{langue}-{auteur}-{titre-court}.pdf`, en ASCII minuscule avec des tirets. Exemple : `fr-tocqueville-democratie-amerique-t1.pdf`.

## Documents retenus

| Fichier | Langue | Titre, auteur | Source (URL exacte) | Licence | Récupéré le |
|---------|--------|---------------|---------------------|---------|-------------|
| *à choisir* | fra | | | Domaine public | |
| *à choisir* | eng | | | Domaine public | |
| *à choisir* | ara | | | Domaine public | |
