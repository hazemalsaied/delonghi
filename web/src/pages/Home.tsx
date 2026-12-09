/**
 * Accueil public (UI-10) : présentation, schéma du pipeline, accès aux documents de
 * démonstration, liens vers le dépôt et vers le CV.
 *
 * **C'est l'écran du `viewer` par excellence : il n'appelle jamais l'API.** Ses données
 * viennent des JSON statiques servis par Firebase Hosting (UI-03, NFR-03, ADR-014), parce
 * que le lien du projet figure sur un CV : la page doit s'afficher immédiatement, sans
 * compte, sans démarrage à froid et sans coût par visite.
 *
 * **Un catalogue vide s'annonce.** Les trois documents de démonstration ne sont pas encore
 * choisis (OPEN-03) ; l'écran dit alors qu'aucune démonstration n'est publiée, au lieu de
 * montrer une grille vide qu'on ne distingue pas d'une panne.
 *
 * **Une adresse absente masque son lien.** Les deux URL d'UI-10 viennent de `site.ts` ; un
 * lien de vitrine qui ne mène nulle part est pire que son absence.
 *
 * Le schéma du pipeline nomme ses quatorze étapes : c'est ce que la présentation doit
 * faire comprendre — ce que le système fait, dans l'ordre où il le fait.
 */

import { Link } from "react-router-dom";

import type { components } from "@/api/schema";
import { Text } from "@/components/Text";
import { useT } from "@/i18n";

type Book = components["schemas"]["Book"];

type HomeProps = {
  /** Le catalogue statique de la démonstration ; vide tant qu'OPEN-03 n'est pas tranché. */
  demos: Book[];
  /** L'URL du dépôt ; vide, le lien n'est pas rendu. */
  repoUrl: string;
  /** L'URL du CV ; vide, le lien n'est pas rendu. */
  cvUrl: string;
};

/** Le titre d'un document, à défaut son nom de fichier. */
function title(book: Book): string {
  const explicit = (book.metadata_explicit ?? {})["title"]?.value;
  return explicit === undefined ? book.original_filename : String(explicit);
}

export function Home({ demos, repoUrl, cvUrl }: HomeProps) {
  const t = useT();

  return (
    <section className="space-y-8 p-6">
      <header className="space-y-2">
        <Text as="h1" className="text-2xl font-semibold">
          {t("home.title")}
        </Text>
        <div data-home-intro>
          <Text className="max-w-3xl text-sm text-muted-foreground">{t("home.intro")}</Text>
        </div>
      </header>

      <section className="space-y-3">
        <Text as="h2" className="text-lg font-semibold">
          {t("home.pipeline.title")}
        </Text>
        {/* Une liste ordonnée plutôt qu'une image : les noms des étapes sont lisibles,
            traduisibles et accessibles, et le schéma reste juste quand une étape change
            de nom. Les clés sont écrites en clair pour la garde d'UI-04. */}
        <ol data-pipeline className="flex flex-wrap gap-2 text-xs">
          <li data-pipeline-step="ingest" className="rounded bg-muted px-2 py-1">
            {t("home.pipeline.steps.ingest")}
          </li>
          <li data-pipeline-step="preanalysis" className="rounded bg-muted px-2 py-1">
            {t("home.pipeline.steps.preanalysis")}
          </li>
          <li data-pipeline-step="cover" className="rounded bg-muted px-2 py-1">
            {t("home.pipeline.steps.cover")}
          </li>
          <li data-pipeline-step="metadata" className="rounded bg-muted px-2 py-1">
            {t("home.pipeline.steps.metadata")}
          </li>
          <li data-pipeline-step="toc_draft" className="rounded bg-muted px-2 py-1">
            {t("home.pipeline.steps.tocDraft")}
          </li>
          <li data-pipeline-step="extract" className="rounded bg-muted px-2 py-1">
            {t("home.pipeline.steps.extract")}
          </li>
          <li data-pipeline-step="toc_verify" className="rounded bg-muted px-2 py-1">
            {t("home.pipeline.steps.tocVerify")}
          </li>
          <li data-pipeline-step="structure" className="rounded bg-muted px-2 py-1">
            {t("home.pipeline.steps.structure")}
          </li>
          <li data-pipeline-step="summary_plan" className="rounded bg-muted px-2 py-1">
            {t("home.pipeline.steps.summaryPlan")}
          </li>
          <li data-pipeline-step="summarize" className="rounded bg-muted px-2 py-1">
            {t("home.pipeline.steps.summarize")}
          </li>
          <li data-pipeline-step="thematic" className="rounded bg-muted px-2 py-1">
            {t("home.pipeline.steps.thematic")}
          </li>
          <li data-pipeline-step="translate" className="rounded bg-muted px-2 py-1">
            {t("home.pipeline.steps.translate")}
          </li>
          <li data-pipeline-step="chunk" className="rounded bg-muted px-2 py-1">
            {t("home.pipeline.steps.chunk")}
          </li>
          <li data-pipeline-step="export" className="rounded bg-muted px-2 py-1">
            {t("home.pipeline.steps.export")}
          </li>
        </ol>
      </section>

      <section className="space-y-3">
        <Text as="h2" className="text-lg font-semibold">
          {t("home.demos.title")}
        </Text>
        {demos.length === 0 ? (
          <div data-demo-empty>
            <Text className="text-sm text-muted-foreground">{t("home.demos.empty")}</Text>
          </div>
        ) : (
          <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3">
            {demos.map((book) => (
              <li key={book.slug} data-demo={book.slug}>
                {/* Le lecteur de **démonstration**, servi par les JSON statiques, et non
                    le lecteur authentifié de `/books/:slug` : un `viewer` qui y
                    atterrirait déclencherait des appels à l'API que NFR-03 interdit. */}
                <Link
                  to={`/demo/books/${book.slug}`}
                  className="block space-y-2 hover:underline"
                >
                  {book.cover === null || book.cover === undefined ? null : (
                    <img
                      src={book.cover.thumb_uri}
                      alt={t("home.demos.coverAlt")}
                      loading="lazy"
                      className="aspect-2/3 w-full rounded-md border border-border object-cover"
                    />
                  )}
                  {/* Le titre peut être en arabe (NFR-ML-04). */}
                  <Text className="text-sm font-medium">{title(book)}</Text>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      <footer className="flex flex-wrap gap-4 text-sm">
        {repoUrl === "" ? null : (
          <a data-site-link="repo" href={repoUrl} className="hover:underline">
            {t("home.links.repo")}
          </a>
        )}
        {cvUrl === "" ? null : (
          <a data-site-link="cv" href={cvUrl} className="hover:underline">
            {t("home.links.cv")}
          </a>
        )}
      </footer>
    </section>
  );
}
