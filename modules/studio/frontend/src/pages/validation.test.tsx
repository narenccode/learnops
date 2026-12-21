import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { App } from "../App";
import { fill, strings } from "../strings";

afterEach(() => {
  cleanup();
  window.location.hash = "";
  vi.unstubAllGlobals();
});

const id = "0b6f3f0e-4b1a-4c43-9d6e-2f6c2f0a9b11";
const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }));
const item = {
  id,
  slug: "intro-python",
  created_at: "2026-12-10T08:00:00Z",
  current: { number: 3, content_hash: "h", created_at: "2026-12-12T09:30:00Z" },
};
const clean = {
  ok: true,
  errors: [],
  not_checked: [],
  rules_ran: true,
  findings: [],
  rules_not_checked: [],
};

const activity = (idnumber: string, type: string, title: string) => ({
  idnumber,
  type,
  title,
  points: null,
});
const outline = {
  package_id: id,
  sections: [
    {
      number: 4,
      title: "Week 1",
      idnumber: "wk-01",
      activities: [
        activity("wk-01-guide", "page", "Week 1 guide"),
        activity("wk-01-link", "url", "Week 1 link"),
      ],
    },
  ],
};
let outlineStatus = 200;

afterEach(() => {
  outlineStatus = 200;
});

function open(...answers: (() => Promise<Response>)[]) {
  let round = 0;
  const fetchFn = vi.fn((url: string) => {
    if (url.endsWith("/outline")) return json(outline, outlineStatus);
    if (!url.endsWith("/validation")) return json(item);
    const answer = answers[Math.min(round, answers.length - 1)];
    round += 1;
    return answer ? answer() : json({});
  });
  vi.stubGlobal("fetch", fetchFn);
  window.location.hash = `#/packages/${id}`;
  render(<App />);
  return fetchFn;
}

const done = (result: object) => () => json({ version: 3, state: "done", result });

test("a clean result says so", async () => {
  open(done(clean));
  expect(await screen.findByText(strings.checkPassed)).toBeTruthy();
});

test("errors and findings are listed under their item with what to do", async () => {
  open(
    done({
      ...clean,
      ok: false,
      errors: [
        { code: "a", message: "The page has no text.", fix_hint: "Write it.", idnumber: "wk-01" },
        { code: "b", message: "The course has no title.", fix_hint: "Add one.", idnumber: null },
      ],
      findings: [
        {
          rule: "CK-02",
          severity: "error",
          message: "No way to finish it.",
          fix_hint: "Set completion.",
          idnumber: "wk-01",
        },
      ],
    }),
  );
  expect(await screen.findByText(fill(strings.checkFound, { count: 3 }))).toBeTruthy();
  const week = screen.getByRole("list", { name: "wk-01" });
  expect(week.textContent).toContain("The page has no text. Write it.");
  expect(week.textContent).toContain("No way to finish it. Set completion.");
  expect(screen.getByRole("list", { name: strings.checkWholePackage }).textContent).toContain(
    "The course has no title.",
  );
});

test("what was not checked is listed, so a clean result is not read as a full check", async () => {
  open(
    done({
      ...clean,
      rules_ran: false,
      not_checked: [{ code: "n", message: "Media files were not checked.", fix_hint: "" }],
    }),
  );
  expect(await screen.findByText(/Media files were not checked\./)).toBeTruthy();
  expect(screen.getByText(strings.checkRulesNotRun)).toBeTruthy();
  expect(screen.getByText(fill(strings.checkNotChecked, { count: 1 }))).toBeTruthy();
});

test("a waiting validation is asked for again until it is done", async () => {
  open(() => json({ version: 3, state: "queued", result: null }), done(clean));
  expect(await screen.findByText(strings.checkWaiting)).toBeTruthy();
  expect(await screen.findByText(strings.checkPassed, {}, { timeout: 4000 })).toBeTruthy();
});

test("a validation that could not run says why", async () => {
  open(() =>
    json({ version: 3, state: "failed", result: { messages: ["The file cannot be read."] } }),
  );
  expect(await screen.findByText("The file cannot be read.")).toBeTruthy();
  expect(screen.getByText(strings.checkFailed)).toBeTruthy();
});

test("a refusal shows the service's words", async () => {
  open(() => json({ error: "database_unavailable", message: "Try again soon." }, 503));
  expect((await screen.findByRole("alert")).textContent).toBe("Try again soon.");
});

const problem = (idnumber: string) => ({
  code: "a",
  message: `Problem in ${idnumber}.`,
  fix_hint: "Mend it.",
  idnumber,
});
const broken = (...names: string[]) => done({ ...clean, ok: false, errors: names.map(problem) });

test("a problem in an activity with text links to its edit form", async () => {
  open(broken("wk-01-guide"));
  const link = await screen.findByRole("link", {
    name: fill(strings.editActivity, { title: "Week 1 guide" }),
  });
  expect(link.getAttribute("href")).toBe(`#/packages/${id}/activities/wk-01-guide`);
});

test("a week, or an activity without text to edit, gets no link", async () => {
  const fetchFn = open(broken("wk-01", "wk-01-link", "wk-01-guide"));
  await screen.findByRole("link", { name: fill(strings.editActivity, { title: "Week 1 guide" }) });
  expect(screen.getAllByRole("link", { name: /^Edit / })).toHaveLength(1);
  expect(screen.getByRole("list", { name: "wk-01-link" }).textContent).toContain("Problem in");
  expect(fetchFn.mock.calls.filter(([url]) => url.endsWith("/outline"))).toHaveLength(1);
});

test("the problems are still listed when the outline cannot be read", async () => {
  outlineStatus = 422;
  open(broken("wk-01-guide"));
  expect(await screen.findByRole("list", { name: "wk-01-guide" })).toBeTruthy();
  expect(screen.queryByRole("link", { name: /^Edit / })).toBeNull();
});

test("the outline is not asked for when no problem names an item", async () => {
  const fetchFn = open(done(clean));
  await screen.findByText(strings.checkPassed);
  expect(fetchFn.mock.calls.some(([url]) => url.endsWith("/outline"))).toBe(false);
});
