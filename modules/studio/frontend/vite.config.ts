import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

import { fillHtml } from "./src/htmlStrings";

// `base: "./"` makes every link in the built page relative, so the pages work under any path prefix the
// gateway or the reverse proxy puts in front of studio-web.
// Fills the `{{name}}` placeholders of index.html from src/strings.ts, in `npm run dev` and in the build.
const htmlStrings = {
  name: "html-strings",
  transformIndexHtml: (html: string) => fillHtml(html),
};

export default defineConfig({
  base: "./",
  plugins: [react(), htmlStrings],
  build: { outDir: "dist", sourcemap: false },
  test: { environment: "happy-dom", include: ["src/**/*.test.{ts,tsx}"] },
});
