// Builds the UI into src/musicamea/frontend/, which the server serves as it is (no Node on
// the server). Fixed file names: StaticFiles revalidates with ETags, so no hashes needed.
import { writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { resolve } from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";
import { fingerprint } from "./fingerprint.ts";

const ROOT = fileURLToPath(new URL(".", import.meta.url));
const OUT = resolve(ROOT, "../src/musicamea/frontend");
// `make ui-dev`: API calls go to the musicamea web server (make web / make dev).
const API = process.env.MUSICAMEA_API ?? "http://localhost:8766";

function stamp(): Plugin {
  return {
    name: "musicamea-stamp",
    apply: "build",
    closeBundle() {
      const source = fingerprint(ROOT);
      writeFileSync(resolve(OUT, "build.json"), JSON.stringify({ source }, null, 2) + "\n");
    },
  };
}

export default defineConfig({
  plugins: [react(), stamp()],
  build: {
    outDir: OUT,
    emptyOutDir: true,
    target: "safari16",
    rollupOptions: {
      output: {
        entryFileNames: "assets/app.js",
        chunkFileNames: "assets/[name].js",
        assetFileNames: (asset) =>
          asset.names.some((n) => n.endsWith(".css")) ? "assets/app.css" : "assets/[name][extname]",
      },
    },
  },
  server: {
    proxy: { "/api": API, "/covers": API },
  },
});
