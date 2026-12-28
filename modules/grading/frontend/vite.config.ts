import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

import { fakeApi } from "./dev/fakeApi";
import { fillHtml } from "./src/htmlStrings";

// `base: "./"` makes every link in the built page relative, so the pages work under any path prefix the
// gateway or the reverse proxy puts in front of grading-web (the pages are served at <prefix>/app/).
// index.html's `{{name}}` placeholders are filled from src/strings.ts, in `npm run dev` and in the build.
const htmlStrings = {
  name: "html-strings",
  transformIndexHtml: (html: string) => fillHtml(html),
};

export default defineConfig({
  base: "./",
  // `fakeApi` answers /api/... with made-up test data in `npm run dev` only (apply: "serve"); the build has
  // no trace of it, and the real service answers in production.
  plugins: [react(), htmlStrings, fakeApi()],
  build: { outDir: "dist", sourcemap: false },
  test: { environment: "happy-dom", include: ["src/**/*.test.{ts,tsx}", "dev/**/*.test.ts"] },
});
