/// <reference types="vitest/config" />
import { fileURLToPath, URL } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  server: {
    // En développement l'API tourne ailleurs : le front l'appelle sur un chemin
    // relatif (`/api`) et Vite relaie, ce qui évite toute configuration CORS.
    proxy: {
      "/api": {
        target: process.env.VITE_API_PROXY_TARGET ?? "http://127.0.0.1:8000",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./vitest.setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    // `globals` sert moins aux tests, qui importent tout de `vitest`, qu'à Testing
    // Library : c'est à ce moment-là qu'elle enregistre son `cleanup` automatique
    // entre deux tests, sans quoi les rendus s'empilent dans le même document.
    globals: true,
    env: {
      // En production la base de l'API est un chemin relatif, relayé par Firebase
      // Hosting. Hors navigateur, `new Request("/api/me")` est invalide : les tests
      // ont donc besoin d'une base absolue, qui n'est jamais servie.
      VITE_API_BASE_URL: "http://api.test",
    },
  },
});
