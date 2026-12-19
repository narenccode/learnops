// A fake of the Grading service for `npm run dev` only: made-up test data (fictional Moodle user ids and
// assignment idnumbers, no real learner or course; root CLAUDE.md rule 4). The plugin applies to the dev
// server alone, so the built pages never contain it. `GRADING_FAKE_ROLE=learner npm run dev` shows the
// refusal a learner sees.
import { loadEnv, type Plugin } from "vite";

import type { SubmissionRow } from "../src/types";

const COURSE = "6";
const PAGE_SIZE = 50;
const STATES = ["drafted", "in_review", "approved", "write_queued", "written", "checked"];

export function fakeRows(count: number): SubmissionRow[] {
  return Array.from({ length: count }, (_, i) => {
    const flagged = i % 7 === 3 ? 1 : 0;
    const unavailable = i % 11 === 5 ? 1 : 0;
    const draft = i % 13 === 8 ? "unavailable" : "ok";
    return {
      version: `00000000-0000-4000-8000-${String(i + 1).padStart(12, "0")}`,
      // One idnumber holds markup, to show that the page prints it as text.
      assignment: i === 2 ? "<b>demo-project</b>" : i % 2 === 0 ? "demo-project" : "demo-report",
      learner: 9000 + i,
      state: STATES[i % STATES.length] ?? "drafted",
      draft,
      draft_total: draft === "ok" && unavailable === 0 ? 10 + (i % 15) : null,
      flagged,
      unavailable,
    };
  });
}

const ROWS = fakeRows(120);

export function answer(url: string, role: string): { status: number; body: unknown } | null {
  const { pathname, searchParams } = new URL(url, "http://fake.invalid");
  if (!pathname.startsWith("/api/")) return null;
  if (role !== "mentor" && role !== "administrator") {
    return {
      status: 403,
      body: {
        code: "not_allowed",
        message: "The grading assistant is not available in this version for your role.",
        hint: "Mentors and administrators can open it from the course in Moodle.",
      },
    };
  }
  if (pathname === "/api/session") {
    return {
      status: 200,
      body: { role, course: { id: COURSE, title: "Demo course (test data)" } },
    };
  }
  if (pathname === `/api/courses/${COURSE}/submissions`) {
    const page = Number(searchParams.get("page") ?? "1");
    const start = (page - 1) * PAGE_SIZE;
    return {
      status: 200,
      body: {
        page,
        page_size: PAGE_SIZE,
        total: ROWS.length,
        submissions: ROWS.slice(start, start + PAGE_SIZE),
      },
    };
  }
  return {
    status: 404,
    body: {
      code: "not_found",
      message: "The fake service has no answer here.",
      hint: "Only the routes the pages use are faked.",
    },
  };
}

export function fakeApi(): Plugin {
  return {
    name: "grading-fake-api",
    apply: "serve",
    configureServer(server) {
      const env = loadEnv(server.config.mode, server.config.root, "GRADING_FAKE_");
      const role = env.GRADING_FAKE_ROLE ?? "mentor";
      server.middlewares.use((req, res, next) => {
        const found = answer(req.url ?? "/", role);
        if (found === null) {
          next();
          return;
        }
        res.statusCode = found.status;
        res.setHeader("Content-Type", "application/json");
        res.setHeader("Cache-Control", "no-store");
        res.end(JSON.stringify(found.body));
      });
    },
  };
}
