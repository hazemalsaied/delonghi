import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "@/App";
import { AuthProvider } from "@/auth/AuthProvider";
import { I18nProvider } from "@/i18n";

import "./index.css";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Les artefacts d'un document ne bougent qu'à la fin d'une étape : inutile de
      // réinterroger l'API à chaque retour de focus.
      refetchOnWindowFocus: false,
      staleTime: 30_000,
    },
  },
});

const container = document.getElementById("root");
if (container === null) {
  throw new Error("missing #root element in index.html");
}

createRoot(container).render(
  <StrictMode>
    <I18nProvider>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <App />
        </AuthProvider>
      </QueryClientProvider>
    </I18nProvider>
  </StrictMode>,
);
