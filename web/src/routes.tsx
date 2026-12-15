/**
 * Routes de l'application (UI-01) : chaque écran du §16.2 est atteignable par une URL
 * propre, ce qui rend partageable l'adresse d'un lecteur, d'une fiche ou d'une
 * couverture.
 *
 * C'est ici — et non dans les écrans — que les données sont chargées : un écran reste
 * une fonction de ses props, et c'est ce qui permettra à T-051 de servir les documents
 * de démonstration depuis des JSON statiques, sans appel à l'API (UI-03).
 *
 * La fiche vit sous `/books/:slug/document` : `/books/:slug` est le lecteur (UI-12), et
 * la couverture sous `/books/:slug/cover` — adressée par le seul `slug`, pour qu'un
 * document issu d'un batch s'y rectifie comme un document One Shot (P2-07).
 */

import type { ReactNode } from "react";

import { useQuery } from "@tanstack/react-query";
import { Navigate, Route, Routes, useParams } from "react-router-dom";

import {
  useAdminConfig,
  useApproveRequest,
  useDashboard,
  useRejectRequest,
  useRequests,
  useSaveAdminConfig,
  useUpdateUser,
  useUsers,
} from "@/api/admin";
import { useBatch, useBatches, useValidateBatch } from "@/api/batches";
import { useBook, useBooks, useReaderArtifacts } from "@/api/books";
import { useMe, useSubmitIngestion } from "@/api/ingestion";
import { useBookJobs, useJob, useRerunStep, useRunNow } from "@/api/jobs";
import {
  useCoverPages,
  useCreateProfile,
  useDeleteProfile,
  usePatchMetadata,
  useRectifyCover,
  useRequestTranslation,
  useTranslationProfiles,
  useTranslations,
  useUpdateProfile,
  useUploadImage,
  useUsage,
} from "@/api/documents";
import { Text } from "@/components/Text";
import { useT } from "@/i18n";
import { atLeast } from "@/lib/roles";
import { CATALOG_URL, loadDemoCatalog } from "@/demo/catalog";
import { loadDemoBook, loadDemoReaderArtifacts } from "@/demo/reader";
import { Book } from "@/pages/Book";
import { AdminNav } from "@/pages/admin/AdminNav";
import { Config } from "@/pages/admin/Config";
import { Cover } from "@/pages/Cover";
import { Dashboard } from "@/pages/admin/Dashboard";
import { Requests } from "@/pages/admin/Requests";
import { SharedProfiles } from "@/pages/admin/SharedProfiles";
import { Users } from "@/pages/admin/Users";
import {
  usePatchDocumentKind,
  useReplaceSummaryPlan,
  useReplaceToc,
  useReview,
  useSourcePdf,
  useSummaryPlan,
  useToc,
  useValidate,
} from "@/api/review";
import { PlanEditor } from "@/components/plan/PlanEditor";
import { TocEditor } from "@/components/toc/TocEditor";
import { BatchReview } from "@/pages/BatchReview";
import { Batches } from "@/pages/Batches";
import { Jobs } from "@/pages/Jobs";
import { Library } from "@/pages/Library";
import { NewIngestion } from "@/pages/NewIngestion";
import { Reader } from "@/pages/Reader";
import { CV_URL, REPO_URL } from "@/site";
import configSchema from "../config.schema.json";
import presets from "../presets.json";
import { Home } from "@/pages/Home";
import { Review } from "@/pages/Review";
import { TranslationProfiles } from "@/pages/TranslationProfiles";
import { Translations } from "@/pages/Translations";

function Status({ children }: { children: ReactNode }) {
  return <Text className="p-4 text-sm text-muted-foreground">{children}</Text>;
}

/**
 * Le refus d'une écriture, affiché avec son code d'erreur (API-05).
 *
 * Sans cela un clic refusé — une métadonnée rejetée, une rectification invalide, un 403
 * sur un profil partagé qui n'est pas le sien (ROLE-05) — reste un clic sans effet
 * visible, ce qui est la pire des réponses : l'utilisateur recommence.
 */
function Failures({ errors }: { errors: (Error | null)[] }) {
  const t = useT();
  const failed = errors.filter((error): error is Error => error !== null);
  if (failed.length === 0) {
    return null;
  }
  return (
    <div data-action-error role="alert" className="px-4 pt-4">
      <Text className="text-sm text-destructive">
        {`${t("app.actionFailed")} ${failed.map((error) => error.message).join(", ")}`}
      </Text>
    </div>
  );
}

/**
 * Accueil public (UI-10) : le seul écran que visite un `viewer`.
 *
 * Ses données viennent des JSON statiques (UI-03, NFR-03) : aucune lecture de l'API
 * n'apparaît ici, et c'est la garde que `tests/unit/web/test_home.py` vérifie sur le
 * chemin de données entier — pas seulement sur l'écran.
 *
 * Un catalogue qui n'a pas pu être lu donne une liste vide, jamais un écran d'erreur :
 * tant qu'OPEN-03 n'est pas tranché, « rien n'est encore publié » est la vérité.
 */
function HomeRoute() {
  // La clé de cache est l'adresse du fichier statique : la source est ainsi visible là où
  // l'écran est alimenté, et non deux modules plus loin. `staleTime: Infinity` parce que
  // ces fichiers ne changent qu'à une publication de la démonstration.
  const catalog = useQuery({
    // L'espace de cache, puis l'adresse du fichier statique : la source de l'écran se
    // lit là où il est alimenté, et non deux modules plus loin.
    queryKey: ["demo", CATALOG_URL],
    queryFn: loadDemoCatalog,
    staleTime: Infinity,
  });
  return <Home demos={catalog.data ?? []} repoUrl={REPO_URL} cvUrl={CV_URL} />;
}

function LibraryRoute() {
  const t = useT();
  const { data, isPending, isError } = useBooks();

  if (isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (isError || data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  return <Library books={data} />;
}

function ReaderRoute() {
  const t = useT();
  const { slug = "" } = useParams();
  const book = useBook(slug);
  // Les artefacts dépendent de `current_version` : ils attendent le document.
  const artifacts = useReaderArtifacts(book.data);

  if (book.isPending || artifacts.isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (book.isError || book.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  if (artifacts.isError || artifacts.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  if (artifacts.data.pdfUrl === undefined) {
    // Le PDF source est écrit par P0 : son absence veut dire que l'ingestion n'a pas
    // abouti, pas que le lecteur est cassé.
    return <Status>{t("reader.noSource")}</Status>;
  }

  return (
    <Reader
      book={book.data}
      pages={artifacts.data.pages}
      pdfUrl={artifacts.data.pdfUrl}
      chunks={artifacts.data.chunks}
      urlFor={artifacts.data.urlFor}
    />
  );
}

/**
 * Lecteur de démonstration (UI-03, UI-12, NFR-03, ADR-014, T-064) : un visiteur
 * anonyme, sans compte et sans quota (ROLE-12). Même écran que le lecteur ouvert aux
 * comptes connus, alimenté par une source différente, lue sous `/demo/`, jamais par
 * l'API ni par un lien signé — la garde qui le vérifie couvre déjà tout chemin
 * commençant par `/demo`, sans modification de sa part.
 */
function DemoReaderRoute() {
  const t = useT();
  const { slug = "" } = useParams();
  const book = useQuery({
    queryKey: ["demo", "books", slug],
    enabled: slug !== "",
    queryFn: async () => {
      const result = await loadDemoBook(slug);
      if (result === undefined) {
        // `undefined` n'est pas une valeur de requête valide : un slug sans
        // publication doit se lire comme un échec de lecture, pas comme une absence
        // de données qui laisserait la requête indéfiniment en chargement.
        throw new Error("no demo document for this slug");
      }
      return result;
    },
    // Une publication de la démonstration ne change pas pendant la visite : pas de
    // redemande en arrière-plan à surveiller.
    staleTime: Infinity,
  });
  const artifacts = useQuery({
    queryKey: ["demo", "books", slug, "artifacts"],
    enabled: book.data !== undefined,
    queryFn: () => {
      if (book.data === undefined) {
        throw new Error("the demo document must be loaded before its artifacts");
      }
      return loadDemoReaderArtifacts(book.data);
    },
    staleTime: Infinity,
  });

  if (book.isPending || (book.data !== undefined && artifacts.isPending)) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (book.isError || book.data === undefined) {
    // Un slug publié nulle part : le lien ne venait pas de l'accueil, ou la
    // publication a été retirée depuis.
    return <Status>{t("app.error")}</Status>;
  }
  if (artifacts.isError || artifacts.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  if (artifacts.data.pdfUrl === undefined) {
    return <Status>{t("reader.noSource")}</Status>;
  }

  return (
    <Reader
      book={book.data}
      pages={artifacts.data.pages}
      pdfUrl={artifacts.data.pdfUrl}
      chunks={artifacts.data.chunks}
      urlFor={artifacts.data.urlFor}
    />
  );
}

function BookRoute() {
  const t = useT();
  const { slug = "" } = useParams();
  const book = useBook(slug);
  const usage = useUsage(slug);
  // ROLE-11 : le rôle et l'identité viennent de `GET /me`, jamais d'un jeton décodé ici.
  // Leur absence n'empêche pas la lecture : elle n'offre simplement aucune écriture.
  const me = useMe();
  const patch = usePatchMetadata(slug);
  // SEQ-16 : découvrabilité du job le plus récent, pour le lien d'UI-20. Non bloquant —
  // une erreur ou un rôle trop bas (la route exige `tester`) laisse simplement le lien
  // absent, plutôt que de refuser la fiche elle-même.
  const jobs = useBookJobs(slug);

  // L'erreur d'abord : `useUsage` dépend du document et reste `pending` tant qu'il
  // n'est pas là, donc tester l'attente en premier afficherait « chargement » pour
  // toujours quand le document échoue.
  if (book.isError || usage.isError) {
    return <Status>{t("app.error")}</Status>;
  }
  if (book.isPending || usage.isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (book.data === undefined || usage.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  return (
    <>
      <Failures errors={[patch.error ?? null]} />
      <Book
        book={book.data}
        usage={usage.data}
        role={me.data?.role}
        currentUserId={me.data?.id ?? ""}
        latestJobId={jobs.data?.[0]?.id ?? null}
        onSaveMetadata={patch.mutate}
      />
    </>
  );
}

function CoverRoute() {
  const t = useT();
  const { slug = "" } = useParams();
  const book = useBook(slug);
  const thumbnails = useCoverPages(book.data);
  const me = useMe();
  const rectify = useRectifyCover(slug);
  const upload = useUploadImage();

  // `useCoverPages` est désactivée tant que le document n'est pas chargé : elle reste
  // donc `pending`, et tester l'attente avant l'erreur bloquerait l'écran sur
  // « chargement » lorsque le document est en échec.
  if (book.isError || thumbnails.isError) {
    return <Status>{t("app.error")}</Status>;
  }
  if (book.isPending || thumbnails.isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (book.data === undefined || thumbnails.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  return (
    <>
      <Failures errors={[rectify.error ?? null, upload.error ?? null]} />
      <Cover
        book={book.data}
        pages={thumbnails.data.pages}
        urlFor={thumbnails.data.urlFor}
        role={me.data?.role}
        currentUserId={me.data?.id ?? ""}
        onRectify={rectify.mutate}
        onUpload={(file) => upload.mutateAsync(file)}
      />
    </>
  );
}

function TranslationsRoute() {
  const t = useT();
  const { slug = "" } = useParams();
  const book = useBook(slug);
  const translations = useTranslations(slug);
  const profiles = useTranslationProfiles();
  const me = useMe();
  const request = useRequestTranslation(slug);

  if (book.isError || translations.isError) {
    return <Status>{t("app.error")}</Status>;
  }
  if (book.isPending || translations.isPending || profiles.isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (book.data === undefined || translations.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  return (
    <>
      <Failures errors={[request.error ?? null]} />
      <Translations
        book={book.data}
        profiles={profiles.data ?? []}
        translations={translations.data}
        role={me.data?.role}
        currentUserId={me.data?.id ?? ""}
        onTranslate={request.mutate}
      />
    </>
  );
}

function TranslationProfilesRoute() {
  const t = useT();
  const profiles = useTranslationProfiles();
  const me = useMe();
  const create = useCreateProfile();
  const update = useUpdateProfile();
  const remove = useDeleteProfile();

  if (profiles.isError) {
    return <Status>{t("app.error")}</Status>;
  }
  if (profiles.isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (profiles.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  return (
    <>
      <Failures errors={[create.error ?? null, update.error ?? null, remove.error ?? null]} />
      <TranslationProfiles
        profiles={profiles.data}
        role={me.data?.role}
        currentUserId={me.data?.id ?? ""}
        onCreate={create.mutate}
      onUpdate={(id, patch) => update.mutate({ id, patch })}
        onDelete={remove.mutate}
      />
    </>
  );
}

/**
 * Écran de correction de la TDM (UI-14), adressable pour lui-même.
 *
 * Le même composant est monté dans l'écran de revue (UI-22) : UI-01 exige que chaque
 * écran du §16.2 ait son URL, et UI-22 en réunit plusieurs.
 */
function TocRoute() {
  const t = useT();
  const { slug = "" } = useParams();
  const book = useBook(slug);
  const toc = useToc(slug);
  const pdf = useSourcePdf(book.data);
  const replace = useReplaceToc(slug);

  if (book.isError || toc.isError) {
    return <Status>{t("app.error")}</Status>;
  }
  if (book.isPending || toc.isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (toc.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  return (
    <>
      <Failures errors={[replace.error ?? null]} />
      <TocEditor
        entries={toc.data.entries}
        pageImages={toc.data.page_images}
        pdfUrl={pdf.data}
        onSave={replace.mutate}
      />
    </>
  );
}

/** Éditeur du plan de résumés (UI-16), adressable pour lui-même. */
function PlanRoute() {
  const t = useT();
  const { slug = "" } = useParams();
  const plan = useSummaryPlan(slug);
  const replace = useReplaceSummaryPlan(slug);

  if (plan.isError) {
    return <Status>{t("app.error")}</Status>;
  }
  if (plan.isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (plan.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  // Le refus du serveur est passé au composant, qui le montre sans perdre l'édition :
  // un plan révisé est refusé, jamais réparé (P8-05).
  return <PlanEditor plan={plan.data} error={replace.error ?? null} onSave={replace.mutate} />;
}

/** Revue et validation d'un document (UI-22, document seul ; le batch est T-060). */
function ReviewRoute() {
  const t = useT();
  const { slug = "" } = useParams();
  const book = useBook(slug);
  const review = useReview(slug);
  const toc = useToc(slug);
  const pdf = useSourcePdf(book.data);
  const saveToc = useReplaceToc(slug);
  const savePlan = useReplaceSummaryPlan(slug);
  const changeKind = usePatchDocumentKind(slug);
  const validate = useValidate(slug);

  if (book.isError || review.isError || toc.isError) {
    return <Status>{t("app.error")}</Status>;
  }
  if (book.isPending || review.isPending || toc.isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (book.data === undefined || review.data === undefined || toc.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  return (
    <>
      <Failures
        errors={[
          saveToc.error ?? null,
          savePlan.error ?? null,
          changeKind.error ?? null,
          validate.error ?? null,
        ]}
      />
      <Review
        book={book.data}
        toc={toc.data}
        plan={review.data.summary_plan ?? null}
        planError={savePlan.error ?? null}
        lowConfidencePages={review.data.low_confidence_pages}
        pdfUrl={pdf.data}
        onSaveToc={saveToc.mutate}
        onSavePlan={savePlan.mutate}
        onChangeKind={changeKind.mutate}
        onValidate={validate.mutate}
      />
    </>
  );
}

/** Liste des lots (SEQ-13) : c'est elle qui rend un `batch_id` retrouvable. */
function BatchesRoute() {
  const t = useT();
  const batches = useBatches();

  if (batches.isError) {
    return <Status>{t("app.error")}</Status>;
  }
  if (batches.isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (batches.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  return <Batches batches={batches.data} />;
}

/** Revue groupée d'un lot (UI-22 seconde moitié, SEQ-10). */
function BatchReviewRoute() {
  const t = useT();
  const { batchId = "" } = useParams();
  const batch = useBatch(batchId);
  const validate = useValidateBatch(batchId);

  if (batch.isError) {
    return <Status>{t("app.error")}</Status>;
  }
  if (batch.isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (batch.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  return (
    <>
      <Failures errors={[validate.error ?? null]} />
      <BatchReview batch={batch.data} onValidate={validate.mutate} />
    </>
  );
}

/** Écran de dépôt (UI-19). Le rôle vient de `GET /me`, jamais du jeton décodé ici. */
function NewIngestionRoute() {
  const t = useT();
  const me = useMe();
  const submit = useSubmitIngestion();

  if (me.isError) {
    return <Status>{t("app.error")}</Status>;
  }
  if (me.isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (me.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  return (
    <>
      <Failures errors={[submit.error ?? null]} />
      <NewIngestion
        role={me.data.role}
        presets={presets}
        configSchema={configSchema}
        onSubmit={submit.mutate}
      />
    </>
  );
}

/**
 * Suivi d'un job (UI-20).
 *
 * Le `job_id` n'est découvrable par aucune route : `GET /jobs/{id}` seulement, rien ne
 * liste les jobs ni n'en donne un depuis un slug. Cet écran n'est donc atteignable
 * qu'immédiatement après un lancement — c'est l'objet de T-061.
 */
function JobRoute() {
  const t = useT();
  const { jobId = "" } = useParams();
  const job = useJob(jobId);
  const book = useBook(job.data?.slug ?? "");
  const me = useMe();
  const rerun = useRerunStep(job.data?.slug ?? "", jobId);
  const runNow = useRunNow(jobId);

  if (job.isError) {
    return <Status>{t("app.error")}</Status>;
  }
  if (job.isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (job.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  return (
    <>
      <Failures errors={[rerun.error ?? null, runNow.error ?? null]} />
      <Jobs
        job={job.data}
        // L'état du document est une autre lecture : son absence ne doit pas masquer le
        // suivi, qui sert justement à comprendre pourquoi un document est bloqué.
        documentState={book.data?.state ?? null}
        rerun={rerun.data ?? null}
        // SCH-08 : l'exécution immédiate exige le rôle `batch` — comparé par `atLeast`,
        // les rôles étant cumulatifs (ROLE-10).
        canRunNow={atLeast(me.data?.role, "batch")}
        role={me.data?.role}
        // Le propriétaire vient de la lecture du document, qui peut échouer sans masquer
        // le suivi : `null` n'offre alors aucune action (ROLE-13).
        ownerId={book.data?.owner_id ?? null}
        currentUserId={me.data?.id ?? ""}
        onRerunStep={rerun.mutate}
        onRunNow={() => runNow.mutate()}
      />
    </>
  );
}

/**
 * L'administration n'est offerte qu'au rôle `admin` (ROLE-05).
 *
 * Les routes `/admin/*` exigent de toute façon ce rôle côté serveur : ce qui se décide
 * ici est seulement ce que l'interface **propose**. Offrir un écran dont chaque lecture
 * répondrait 403 est un piège à clics, et l'erreur affichée ne dirait pas pourquoi.
 *
 * Le rôle vient de `GET /me`, jamais d'un jeton décodé dans le front (API-02), et la
 * comparaison passe par `atLeast` : les rôles sont cumulatifs (ROLE-10), et une égalité
 * écrite en dur casserait au premier rôle ajouté au-dessus d'`admin`.
 */
function AdminOnly({ children }: { children: ReactNode }) {
  const t = useT();
  const me = useMe();

  if (me.isError) {
    return <Status>{t("app.error")}</Status>;
  }
  if (me.isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (!atLeast(me.data?.role, "admin")) {
    return (
      <div data-admin-forbidden>
        <Status>{t("app.adminOnly")}</Status>
      </div>
    );
  }
  // Les onglets des cinq volets vivent avec l'administration : sans eux, quatre d'entre
  // eux ne s'atteignaient qu'en tapant leur adresse (UI-01).
  return (
    <>
      <AdminNav />
      {children}
    </>
  );
}

/** Volet « demandes » (UI-21) : les demandes, et les noms de leurs demandeurs. */
function RequestsRoute() {
  const t = useT();
  const requests = useRequests();
  // Les utilisateurs servent à nommer les demandeurs : leur absence ne doit pas masquer
  // la file, qui est la seule chose qu'un `tester` attend.
  const users = useUsers();
  const approve = useApproveRequest();
  const reject = useRejectRequest();

  if (requests.isError) {
    return <Status>{t("app.error")}</Status>;
  }
  if (requests.isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (requests.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  return (
    <>
      <Failures errors={[approve.error ?? null, reject.error ?? null]} />
      <Requests
        requests={requests.data}
        users={users.data ?? []}
        presets={presets}
        configSchema={configSchema}
        onApprove={(id, body) => approve.mutate({ id, body })}
        onReject={(id, reason) => reject.mutate({ id, reason })}
      />
    </>
  );
}

/** Volet « utilisateurs, rôles et quotas » (UI-21, ROLE-14). */
function UsersRoute() {
  const t = useT();
  const users = useUsers();
  const me = useMe();
  const update = useUpdateUser();

  if (users.isError) {
    return <Status>{t("app.error")}</Status>;
  }
  if (users.isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (users.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  return (
    <>
      <Failures errors={[update.error ?? null]} />
      <Users
        users={users.data}
        currentUserId={me.data?.id ?? ""}
        onUpdate={(id, patch) => update.mutate({ id, patch })}
      />
    </>
  );
}

/** Volet « configuration par défaut et presets » (UI-21, DATA-13, CFG-05). */
function AdminConfigRoute() {
  const t = useT();
  const view = useAdminConfig();
  const save = useSaveAdminConfig();

  if (view.isError) {
    return <Status>{t("app.error")}</Status>;
  }
  if (view.isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (view.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  // Le refus est passé à l'écran, qui le montre sans perdre l'édition : rien n'est
  // persisté par un `PUT` refusé.
  return (
    <Config
      config={view.data.config}
      defaults={view.data.defaults}
      presets={view.data.presets}
      configSchema={configSchema}
      error={save.error ?? null}
      onSave={save.mutate}
    />
  );
}

/** Volet « profils partagés » (UI-21, ROLE-05). */
function SharedProfilesRoute() {
  const t = useT();
  const profiles = useTranslationProfiles();
  const create = useCreateProfile();
  const update = useUpdateProfile();

  if (profiles.isError) {
    return <Status>{t("app.error")}</Status>;
  }
  if (profiles.isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (profiles.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  return (
    <>
      <Failures errors={[create.error ?? null, update.error ?? null]} />
      <SharedProfiles
        profiles={profiles.data}
        onCreate={create.mutate}
        onUpdate={(id, patch) => update.mutate({ id, patch })}
      />
    </>
  );
}

/** Volet « tableau de bord » (UI-21, NFR-41, SEQ-11). */
function DashboardRoute() {
  const t = useT();
  const dashboard = useDashboard();

  if (dashboard.isError) {
    return <Status>{t("app.error")}</Status>;
  }
  if (dashboard.isPending) {
    return <Status>{t("app.loading")}</Status>;
  }
  if (dashboard.data === undefined) {
    return <Status>{t("app.error")}</Status>;
  }
  return <Dashboard dashboard={dashboard.data} />;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<HomeRoute />} />
      <Route path="/library" element={<LibraryRoute />} />
      <Route path="/demo/books/:slug" element={<DemoReaderRoute />} />
      <Route path="/books/:slug" element={<ReaderRoute />} />
      <Route path="/books/:slug/document" element={<BookRoute />} />
      <Route path="/books/:slug/cover" element={<CoverRoute />} />
      <Route path="/books/:slug/translations" element={<TranslationsRoute />} />
      <Route path="/books/:slug/toc" element={<TocRoute />} />
      <Route path="/books/:slug/plan" element={<PlanRoute />} />
      <Route path="/books/:slug/review" element={<ReviewRoute />} />
      <Route path="/ingestion" element={<NewIngestionRoute />} />
      <Route path="/jobs/:jobId" element={<JobRoute />} />
      <Route path="/batches" element={<BatchesRoute />} />
      <Route path="/batches/:batchId/review" element={<BatchReviewRoute />} />
      <Route path="/translation-profiles" element={<TranslationProfilesRoute />} />

      {/* Un volet par URL (UI-01) : chaque écran d'administration est partageable et
          rechargeable, et une erreur sur l'un n'emporte pas les autres. */}
      <Route path="/admin" element={<Navigate to="/admin/dashboard" replace />} />
      <Route
        path="/admin/dashboard"
        element={
          <AdminOnly>
            <DashboardRoute />
          </AdminOnly>
        }
      />
      <Route
        path="/admin/requests"
        element={
          <AdminOnly>
            <RequestsRoute />
          </AdminOnly>
        }
      />
      <Route
        path="/admin/users"
        element={
          <AdminOnly>
            <UsersRoute />
          </AdminOnly>
        }
      />
      <Route
        path="/admin/config"
        element={
          <AdminOnly>
            <AdminConfigRoute />
          </AdminOnly>
        }
      />
      <Route
        path="/admin/profiles"
        element={
          <AdminOnly>
            <SharedProfilesRoute />
          </AdminOnly>
        }
      />
    </Routes>
  );
}
