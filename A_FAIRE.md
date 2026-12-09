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

Si tu ne fais qu'une chose aujourd'hui : **le § 1** (pousser) et **le § 2** (les
`/spec-change` qui restent).

---

## 1. Pousser ce qui est fait

**Où on en est.** `main` a 35 commits que `origin/main` n'a pas. Tous les tests passent :
2341 côté Python, 418 côté front.

```bash
git log --oneline origin/main..main   # ce que tu t'apprêtes à pousser
git push
```

**Pourquoi c'est toi.** `CLAUDE.md` me l'interdit explicitement, et c'est une bonne règle :
pousser est la première action dont les conséquences sortent de ta machine.

**Un point de procédure à arbitrer avant.** La règle du projet est « un ticket = une
branche = une pull request ». Je l'ai respectée partout sauf une fois : **T-062, T-056 et
T-054 partagent une branche**, déjà fusionnée dans `main`. Les trois commits restent
distincts et lisibles, donc si tu travailles sans PR, il n'y a rien à faire. Si tu veux une
PR par ticket, il faut rejouer ces trois commits sur trois branches — dis-le-moi et je le
fais, c'est mécanique (`git cherry-pick`).

---

## 2. Deux `/spec-change` à lancer (le premier est fait)

**Pourquoi toi.** La commande `/spec-change` m'est techniquement interdite, et c'est
volontaire : `SPEC.md` fait foi dans ce projet. Si je pouvais modifier la référence quand
mon code ne lui correspond pas, la référence ne servirait plus à rien — je n'aurais plus
qu'à ajuster la spec à chaque défaut. Les demandes ci-dessous sont donc des propositions, à
lancer avec leur texte, et tu valides ou tu refuses.

### 2.a — La ligne DEC-33, pour l'ADR du découpage de P5 ✅ *fait le 2026-12-09*

T-054 avait changé le contrat d'un port — `Extractor.extract` accepte désormais une plage
de pages — et un changement de contrat demande un ADR, donc une ligne « DEC » au §20.
C'est fait : `SPEC.md` est en **v1.18.0**, le §20 porte DEC-33, le §22 porte sa ligne
d'historique, et `ADR-033` est passée de « Proposée » à **« Acceptée »** (dans l'ADR,
dans l'index `docs/adr/README.md` et dans T-054).

**Aucune exigence n'a été modifiée** : ARCH-43 est un « PEUT » qui était simplement resté
non exercé, et ARCH-35 décrit le port par son rôle, sans sa signature.

### 2.b — Une exigence pour le statut d'un job

**Le problème.** T-056 a corrigé un vrai défaut : `IngestionJob.status` restait `pending`
toute sa vie, donc la route que le §12 décrit comme « statut d'un job » annonçait
« en attente » pour des documents terminés depuis des semaines. Mais **aucune exigence de
`SPEC.md` ne dit quand ce statut doit changer**. Ses tests citent donc `SEQ-12` « par
analogie » — en le disant dans leur docstring — alors que SEQ-12 porte sur l'état du
*document*, pas du job.

**Pourquoi ça compte.** `scripts/trace.py` lit ces docstrings pour construire
`docs/TRACEABILITY.md`. Résultat : la ligne SEQ-12 est désormais chargée d'une trentaine de
tests qui ne la vérifient pas. La traçabilité reste verte, mais elle dit quelque chose de
faux. C'est exactement le genre de petite fausseté qui rend un tableau de bord inutile au
bout d'un an.

```
/spec-change Nouvelle exigence : le statut d'un IngestionJob DOIT refléter l'avancement de
sa séquence courante, dérivé du statut de ses étapes. Aucune exigence ne couvre aujourd'hui
le statut au niveau du job (le §12 le décrit en prose, le §14.2 liste le champ), de sorte
que les tests de T-056 citent SEQ-12 par analogie et chargent sa ligne de traçabilité de
tests qui ne la vérifient pas.
```

### 2.c — Une route pour lister les jobs d'un document

**Le problème.** L'écran de suivi des jobs existe et affiche tout ce qu'UI-20 demande, mais
**on ne peut y arriver que si on connaît déjà le `job_id`**. Le §12 n'expose que
`GET /jobs/{id}` : rien ne liste les jobs, rien ne donne le job d'un document à partir de
son `slug`. L'identifiant n'apparaît donc que dans la réponse du lancement, et disparaît
dès qu'on quitte l'écran.

C'est le même manque que celui que SEQ-13 a comblé pour les lots en v1.17.0, et il se
répare de la même façon.

```
/spec-change Route GET /books/{slug}/jobs au §12 : les jobs d'un document, du plus récent
au plus ancien. Sans elle l'écran de suivi des jobs (UI-20) est inatteignable, le job_id
n'apparaissant que dans la réponse du lancement ; le port StateStore.list_jobs accepte
déjà slug=, donc aucune extension de port.
```

**Ensuite.** Dis-le-moi et j'implémente T-061 (route + écran) dans l'heure.

---

## 3. L'identifiant du modèle Claude et son tarif

**Où ça bloque.** T-052 a livré le fournisseur Claude sur Vertex AI, testé et câblé. Mais
`config/pricing.yaml` ne contient **aucune clé tarifaire pour Claude** : j'y ai laissé un
commentaire à la place.

**Pourquoi je ne l'ai pas inventé.** Le fichier contenait une clé `vertex/claude` marquée
`verified: true` avec des prix. Elle était fausse deux fois — « claude » n'est pas un
identifiant de modèle Vertex, et le fournisseur est `claude` et non `vertex` — et surtout
elle faisait passer des coûts inventés pour des coûts vérifiés. Les identifiants publiés
diffèrent d'une source à l'autre (`claude-opus-5-5`, des formes datées en `@20251001`…) :
j'aurais eu une chance sur trois de tomber juste, et deux sur trois de te facturer des
coûts faux sans que rien ne le signale.

**Ce qu'il faut.** Va dans le Model Garden de Vertex AI, relève l'identifiant **exact** du
modèle Claude que tu veux utiliser et son tarif, puis écris dans `config/pricing.yaml` :

```yaml
  claude/<identifiant-exact>:
    verified: true          # seulement si tu as relevé le prix toi-même
    flat: { input: ..., cached_input: ..., output: ... }
```

Et dans la configuration du modèle :

```yaml
models:
  strong: { provider: claude, model: <identifiant-exact>, region: <région> }
```

**En attendant, le comportement est volontairement strict** : un appel à Claude lève
`PriceUnknownError`. Mieux vaut refuser un appel que le facturer au hasard.

---

## 4. Les trois documents de démonstration (OPEN-03)

**Ce que c'est.** La vitrine du projet montre trois documents du domaine public — un
français, un anglais, un arabe. C'est `OPEN-03` dans `SPEC.md`, resté ouvert depuis le
début.

**Pourquoi c'est à toi.** Ces trois livres seront la première chose que verra quelqu'un qui
ouvre le lien depuis ton CV. Le choix dit ce que le projet sait faire et sur quoi il a été
éprouvé ; ce n'est pas un détail d'implémentation. (Je peux te proposer trois candidats
avec leurs sources si tu préfères arbitrer sur une liste — demande-le.)

**Ce qui est déjà prêt pour les accueillir.** Le script d'export
(`scripts/build_demo.py`), l'accueil public, le chargement du catalogue statique et la
garde « aucun écran de visiteur n'appelle l'API ». Le catalogue vide est géré : l'accueil
annonce qu'aucune démonstration n'est publiée, au lieu d'afficher une grille vide qu'on ne
distingue pas d'une panne.

**⚠ L'ordre compte.** L'accueil renvoie vers `/demo/books/:slug`, une route qui **n'existe
pas encore** : c'est T-064, le lecteur de démonstration. Tant qu'il n'est pas fait, le lien
ne mène nulle part — c'est sans conséquence aujourd'hui, puisque le catalogue est vide et
que le lien n'est donc jamais affiché. Mais **il faut clore T-064 avant de publier le
moindre document**, sinon ta vitrine offrira un lien mort. Une fois les trois documents
choisis, dis-le-moi : j'enchaîne T-064.

---

## 5. Les deux URL de la vitrine

UI-10 demande sur l'accueil un lien vers le dépôt GitHub et un lien vers ton CV. Le fichier
existe, il attend les valeurs :

```ts
// web/src/site.ts
export const REPO_URL = "";   // ← l'URL du dépôt
export const CV_URL = "";     // ← l'URL de ton CV
```

**Pourquoi vides et pas devinées.** Un lien de vitrine qui ne mène nulle part est pire que
son absence : c'est la page qu'un employeur ouvre en premier. L'écran est écrit pour
**masquer** un lien dont l'URL est vide, plutôt que d'afficher un lien mort — tu peux donc
en remplir un seul, ou aucun, sans rien casser.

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

**Le point aveugle de tout ce travail.** Le front est couvert par 418 tests : chaque action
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
| 1 | `git push` | rien n'est perdu, mais rien n'est partagé |
| 2 | trois `/spec-change` | T-061, la traçabilité, l'ADR-033 |
| 3 | identifiant et tarif du modèle Claude | les appels à Claude |
| 4 | trois documents du domaine public | T-051, T-064, la vitrine |
| 5 | les deux URL (dépôt, CV) | les liens de l'accueil |
| 6 | ~20 pages difficiles + transcriptions | T-031 |
| 7 | décisions P0 + corpus + deux fichiers de vérité | T-053 |
| 8 | lancer les tests `live` une fois | la confiance dans les cassettes |
| 9 | `terraform validate`, puis `apply` | le déploiement |
| 10 | ouvrir le front et le regarder | tout ce que les tests ne voient pas |

Les § 2, 3, 4, 5 et 7 se terminent par « dis-le-moi » : dans chacun de ces cas, une fois ta
décision prise ou ta donnée fournie, le code qui s'ensuit est à moi, pas à toi.
