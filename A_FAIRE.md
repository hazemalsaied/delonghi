# Ce qu'il te reste à faire

Ce fichier explique les dix choses que je ne peux pas faire à ta place, pourquoi je ne
peux pas, et comment savoir que c'est fait. Il est classé par ordre d'utilité : le haut
débloque beaucoup, le bas peut attendre.

Pourquoi « je ne peux pas » plutôt que « je n'ai pas eu le temps » : à chaque fois, il
s'agit soit d'une **décision** qui t'appartient (modifier `SPEC.md`, choisir trois livres),
soit d'une **donnée** que je n'ai aucun moyen d'obtenir (l'URL de ton CV, le tarif réel
d'un modèle), soit d'une **action à effet réel** que la convention du projet te réserve
(`git push`, `terraform apply`). Inventer l'une de ces trois choses aurait produit du code
qui a l'air fini et qui est faux — le pire résultat possible.

Si tu ne fais qu'une chose aujourd'hui : **le § 1** (pousser et fusionner les branches qui
restent) — les `/spec-change` du § 2 sont déjà faits.

---

## 1. Pousser ce qui est fait

**Où on en est, au 2026-12-15.** Tous les tests passent : 2350 côté Python, 431 côté front.
Le travail est réparti sur plusieurs branches locales, aucune poussée :

- `main` a 5 commits que `origin/main` n'a pas (dont la fusion de **T-061**, faite avec ton
  accord).
- `t-064-lecteur-demo` contient tout ce qui précède **plus** le `/spec-change` d'OPEN-03,
  **T-064**, les deux URL de la vitrine et la tarification Claude — `main` en est un
  ancêtre direct, donc l'y fusionner serait une simple avance rapide (`git merge
  t-064-lecteur-demo`, sans conflit).
- `open-03-documents-demonstration` est un sous-ensemble de la branche ci-dessus ; une fois
  celle-ci fusionnée, elle n'apporte plus rien de nouveau.

```bash
git checkout main && git merge t-064-lecteur-demo   # avance rapide, à confirmer avec moi
git log --oneline origin/main..main                 # ce que tu t'apprêtes à pousser
git push
```

**Pourquoi c'est toi.** `CLAUDE.md` m'interdit `git push`, et c'est une bonne règle :
pousser est la première action dont les conséquences sortent de ta machine. Je n'ai pas
fait la fusion ci-dessus moi-même : dis-le-moi et je la fais, c'est mécanique.

**Un point de procédure déjà réglé.** T-062, T-056 et T-054 partageaient une branche,
déjà fusionnée dans `main` — les trois commits restent distincts et lisibles, donc si tu
travailles sans PR par ticket, il n'y a rien à faire.

---

## 2. Les trois `/spec-change` — tous faits

Les trois demandes de cette section ont toutes été tranchées et appliquées, dans l'ordre
où elles ont été proposées :

- **2.a — DEC-33** (découpage de P5) ✅ *fait le 2026-12-09*, `SPEC.md` v1.18.0.
- **2.b — SEQ-14/SEQ-15** (statut d'un job dérivé des étapes) ✅ *fait le 2026-12-09*,
  `SPEC.md` v1.19.0 — le statut d'un `IngestionJob` est désormais une exigence normative,
  et non plus une analogie dans les docstrings de T-056.
- **2.c — SEQ-16** (route `GET /books/{slug}/jobs`) ✅ *fait le 2026-12-09*, `SPEC.md`
  v1.20.0, et **implémentée** le 2026-12-14 (T-061 : route, client front, lien depuis la
  fiche du document vers le suivi de son job le plus récent). Fusionnée dans `main`.

Rien n'attend plus de décision sur ces trois points.

---

## 3. L'identifiant du modèle Claude et son tarif ✅ *fait le 2026-12-14*

Tu as renseigné `config/pricing.yaml` toi-même :

```yaml
  claude/claude-sonnet-5-5:
    verified: true
    flat: { input: 2.00, cached_input: 0.10, output: 10.00 }
```

C'était exactement la donnée humaine demandée — l'identifiant **exact** publié par Vertex
AI et son tarif vérifié — je ne pouvais pas l'inventer sans risquer de faire passer un coût
faux pour un coût vérifié (voir plus bas pourquoi).

**Ce qui reste, et qui n'est pas bloquant.** `config/default.yaml` pointe encore
`models.strong` vers DeepSeek ; Claude est câblé et tarifé mais n'est utilisé par aucun
rôle par défaut. Si tu veux t'en servir :

```yaml
models:
  strong: { provider: claude, model: claude-sonnet-5-5, region: <région> }
```

**Pour mémoire, pourquoi je n'avais pas inventé la clé moi-même.** Le fichier contenait
auparavant une clé `vertex/claude` marquée `verified: true` avec des prix : elle était
fausse deux fois (« claude » n'est pas un identifiant de modèle, et le fournisseur est
`claude`, pas `vertex`), et surtout elle faisait passer des coûts inventés pour des coûts
vérifiés. En attendant une clé correcte, le comportement était volontairement strict : un
appel à Claude levait `PriceUnknownError` plutôt que de facturer au hasard.

---

## 4. Les trois documents de démonstration (OPEN-03) — décision prise, dépôt restant

**La décision est tranchée** (`/spec-change` du 2026-12-14, `SPEC.md` v1.20.1) : français
« Le Tour du monde en quatre-vingts jours » (Jules Verne, Wikisource), anglais « Alice's
Adventures in Wonderland » (Lewis Carroll, édition scannée 1898, archive.org), arabe
« مقدمة ابن خلدون » (Ibn Khaldoun, édition scannée 1909-1910, Wikisource arabe).

**Le lecteur qui les servira est fait.** T-064 (`/demo/books/:slug`) est livré, testé et
clos : l'écran qui affichera ces trois documents à un visiteur sans compte existe
désormais. Ce n'était plus l'obstacle.

**Ce qui reste, et qui n'est pas du code.** Déposer réellement les trois PDF : les
ingérer (pipeline normal), puis les marquer `POST /admin/books/{slug}/demo` pour qu'ils
entrent dans le catalogue public et dans l'export statique (`scripts/build_demo.py`). Tant
que ce n'est pas fait, l'accueil public affiche à juste titre « aucune démonstration n'est
publiée » plutôt qu'une grille vide.

---

## 5. Les deux URL de la vitrine ✅ *fait le 2026-12-14*

Tu les as fournies, et elles sont dans `web/src/site.ts` :

```ts
export const REPO_URL = "https://github.com/hazemalsaied/";
export const CV_URL = "https://hazemalsaied.github.io/";
```

---

## 6. Le corpus du benchmark OCR (T-031)

**Ce qui existe.** Tout l'outillage : calcul du CER et du WER, comparaison de trois
moteurs, rapport agrégeant temps et coût par page et par moteur. Testé.

**Ce qui manque.** Les pages. Il en faut une vingtaine, *difficiles* — manuscrites,
scannées de mauvaise qualité, arabe, mise en page complexe —, chacune en deux fichiers de
même nom dans `benchmarks/ocr/pages/` :

```
pages/p01.png   # l'image de la page
pages/p01.txt   # sa transcription de référence, UTF-8, texte brut
```

La transcription doit être le texte **exact** de la page, tel qu'un lecteur humain le
lirait, ponctuation comprise : c'est elle qui sert de vérité, donc une transcription
approximative donnerait un benchmark approximatif. Le format complet est dans
`benchmarks/ocr/README.md`.

**Pourquoi le ticket reste ouvert.** Il avait été décidé explicitement de ne pas le clore
avant que le test `live` ait réellement tourné. Un benchmark dont le jeu de données est
vide ne mesure rien, et le marquer « fait » laisserait croire le contraire.

---

## 7. Les décisions sur P0 et le corpus de référence (T-053)

C'est le plus gros morceau, et le seul qui demande de **réviser la spec parce qu'elle a
tort**, et non parce que le code a tort.

**Le constat.** P0 classe un document en `native`, `scanned` ou `mixed`. Son critère
d'acceptation est « type et langue corrects pour 100 % du corpus ». Trois documents du
corpus ne passent pas, et l'analyse montre que **c'est la règle qui est mal écrite**, pas le
code :

- un scan accompagné d'une couche OCR est classé `native` par la lettre de P0-07, alors
  qu'un humain le dirait scanné ;
- les pages blanches comptent dans le calcul et faussent les proportions ;
- une couche texte illisible (des caractères de contrôle) est comptée comme exploitable
  par P0-03.

**Pourquoi j'ai laissé trois `xfail` plutôt que de les faire passer.** Les faire passer
demandait soit de changer la règle — ce que je ne peux pas faire —, soit de remplacer les
documents du corpus par des documents plus commodes. La seconde option est une tentation
qu'il faut nommer : ce serait truquer le corpus pour qu'il valide une règle fausse. Les
trois `xfail` décrivent fidèlement l'écart entre la spec et la réalité, et c'est
l'information la plus utile qu'ils puissent porter.

**Ce qu'il faut, dans l'ordre.**

1. **Trancher les trois règles**, puis `/spec-change` : classer `scanned` un texte en couche
   OCR invisible, exclure les pages blanches, exiger une proportion minimale de caractères
   exploitables.
2. **Remplacer les PDF du corpus** qui ne respectent pas QA-04 (`fr-native-bookmarks.pdf`
   n'a aucun signet, alors que son nom annonce le contraire).
3. **Produire deux fichiers de vérité de référence** :
   `tests/golden/labels/p1_pages.yaml` et `p3_metadata.yaml`. Les modèles sont à côté
   (`*.example.yaml`). C'est à toi : décider que telle page est une page de titre, c'est
   précisément le jugement humain qu'on mesure.
4. **Lancer les tests `live`** (voir § 8).

---

## 8. Faire tourner les tests `live` au moins une fois

**Pourquoi ça compte.** Toute la suite tourne sans réseau : les réponses de modèles sont
rejouées depuis des cassettes enregistrées. C'est ce qui la rend rapide et reproductible,
et c'est la règle du projet (QA-06). Mais une cassette ne prouve pas qu'une API réelle
répond encore ce qu'elle répondait : **plusieurs tests `live` n'ont jamais tourné pour de
vrai**, notamment celui de Claude sur Vertex AI que je viens d'écrire.

```bash
uv run pytest -m live
```

Les clés attendues (lues depuis l'environnement uniquement, jamais écrites dans le dépôt —
CFG-06) : `DEEPSEEK_API_KEY`, `GOOGLE_CLOUD_PROJECT`, `LANGFUSE_PUBLIC_KEY`,
`LANGFUSE_SECRET_KEY`, et pour Claude `DELONGHI_CLAUDE_MODEL` et `DELONGHI_CLAUDE_REGION`.
Les tests s'ignorent proprement quand une clé manque — donc un `uv run pytest -m live` tout
vert ne veut rien dire s'il n'a rien exécuté : **regarde le nombre de tests ignorés**.

---

## 9. L'infrastructure : vérifier, puis appliquer

Tout est décrit en Terraform dans `infra/`. Je n'ai jamais lancé `terraform apply` ni
`gcloud … deploy`, et je ne le ferai pas : la règle du projet te les réserve, parce que ce
sont les actions qui créent des ressources facturées.

**Mais il y a plus important qu'un `apply`.** Le binaire `terraform` n'existait pas dans
l'environnement où ces fichiers ont été écrits : `terraform fmt -check` et
`terraform validate` n'ont **jamais** été exécutés. Ils sont les véritables garants de la
conformité de ce module — pas une relecture, même attentive.

```bash
cd infra && terraform fmt -check && terraform init && terraform validate && terraform plan
```

Trois points précis sont signalés dans `infra/README.md` comme **non vérifiés contre une
API réelle**, et il faut les confronter à la documentation GCP avant d'appliquer :

1. l'URL exacte de l'API Cloud Run invoquée par Cloud Scheduler ;
2. le fait que `roles/run.invoker` couvre bien `run.jobs.run` (déclencher un *job*) et pas
   seulement l'invocation HTTP d'un *service* ;
3. la forme du corps de surcharge de `POST …/jobs/{job}:run`, utilisée à deux endroits qui
   doivent rester cohérents — la tâche Scheduler et l'adaptateur `CloudRunJobLauncher`.

Une étape ne peut pas être décrite en Terraform : **activer les méthodes de connexion
Firebase Authentication** dans la console. Le support Terraform d'Identity Platform est
trop limité pour ça.

---

## 10. Regarder le front avec tes yeux

**Le point aveugle de tout ce travail.** Le front est couvert par 431 tests : chaque action
est vérifiée, chaque libellé vient du fichier de traduction, chaque garde de rôle est
éprouvée. **Mais personne n'a jamais regardé l'interface.** Un test vérifie qu'un bouton
existe et appelle la bonne fonction ; il ne dit rien de ce que ça donne à l'écran — un
alignement qui part, un contraste illisible, un panneau de configuration de deux mètres de
haut, un écran inutilisable sur un téléphone.

```bash
cd web && npm run dev
```

Vaut la peine d'être regardé en priorité : l'écran de correction de la TDM (images des
pages à côté de la saisie), le panneau de configuration généré depuis le JSON Schema (il
peut être très long), le tableau de bord, et l'accueil public.

---

## Récapitulatif

| § | À faire | Débloque |
|---|---|---|
| 1 | fusionner `t-064-lecteur-demo` dans `main` (avance rapide), puis `git push` | rien n'est perdu, mais rien n'est partagé |
| 2 | ~~trois `/spec-change`~~ — faits | ~~T-061~~ fait, traçabilité propre, ADR-033 accepté |
| 3 | ~~identifiant et tarif du modèle Claude~~ — fait | les appels à Claude sont possibles ; reste à le choisir comme rôle par défaut si tu veux |
| 4 | déposer les trois documents du domaine public (ingestion + marquage `is_demo`) | la vitrine affiche enfin quelque chose — T-051, T-064 sont prêts à les recevoir |
| 5 | ~~les deux URL (dépôt, CV)~~ — faites | les liens de l'accueil fonctionnent |
| 6 | ~20 pages difficiles + transcriptions | T-031 |
| 7 | décisions P0 + corpus + deux fichiers de vérité | T-053 |
| 8 | lancer les tests `live` une fois | la confiance dans les cassettes |
| 9 | `terraform validate`, puis `apply` | le déploiement |
| 10 | ouvrir le front et le regarder, y compris `/demo/books/:slug` | tout ce que les tests ne voient pas |

Les § 2, 3 et 5 sont faits. Le § 4 se termine par « dis-le-moi » une fois les PDF déposés,
si tu veux que je vérifie le résultat (catalogue, export statique).
