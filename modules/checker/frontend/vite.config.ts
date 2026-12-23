import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

import { strings } from "./src/strings";

// `base: "./"` keeps every link relative, so the page works under any path prefix a proxy adds.
export default defineConfig({
  base: "./",
  plugins: [
    react(),
    {
      name: "html-strings",
      // The title and the no-JavaScript message come from the strings file too (PRD UI-07).
      transformIndexHtml: (html: string) =>
        html.replace("{{appName}}", strings.appName).replace("{{noScript}}", strings.noScript),
    },
  ],
  build: { outDir: "dist", sourcemap: false },
  test: { environment: "happy-dom", include: ["src/**/*.test.{ts,tsx}"] },
});
