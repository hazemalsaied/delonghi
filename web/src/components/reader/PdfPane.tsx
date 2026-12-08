/**
 * Panneau de gauche du lecteur (UI-12) : le PDF **original**, rendu par `pdf.js`.
 *
 * Le composant ne détient pas la page courante — il la reçoit, parce que c'est la même
 * valeur que le panneau de texte affiche (synchronisation par page). Un état local
 * ici ferait dériver les deux panneaux dès le premier clic.
 *
 * Le rendu se fait dans un `<canvas>` : c'est l'original qui est affiché, pas une
 * image pré-calculée, pour que l'on puisse comparer ce que le pipeline a extrait avec
 * ce que la page contient réellement.
 */

import * as pdfjs from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { useEffect, useRef } from "react";

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

type PdfPaneProps = {
  url: string;
  page: number;
  className?: string;
};

export function PdfPane({ url, page, className }: PdfPaneProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    // `cancelled` évite d'écrire dans le canvas après un changement de page : deux
    // rendus se chevauchent dès que l'on clique plus vite que `pdf.js` ne dessine.
    let cancelled = false;

    const draw = async () => {
      const canvas = canvasRef.current;
      if (canvas === null) {
        return;
      }
      const document = await pdfjs.getDocument(url).promise;
      const target = Math.min(Math.max(page, 1), document.numPages);
      const pdfPage = await document.getPage(target);
      const viewport = pdfPage.getViewport({ scale: 1.5 });
      // jsdom n'implémente pas `getContext` : le rendu n'a lieu que dans un navigateur,
      // et son absence ne doit pas faire échouer le composant.
      const context = canvas.getContext("2d");
      if (cancelled || context === null) {
        return;
      }
      canvas.width = viewport.width;
      canvas.height = viewport.height;
      await pdfPage.render({ canvas, canvasContext: context, viewport }).promise;
    };

    void draw().catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [url, page]);

  return (
    <div data-pdf-page={page} className={className}>
      <canvas ref={canvasRef} className="h-auto w-full" />
    </div>
  );
}
