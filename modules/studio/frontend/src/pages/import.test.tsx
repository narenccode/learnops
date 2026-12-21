import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { App } from "../App";
import { CSRF_HEADER, forgetToken } from "../api";
import { fill, strings } from "../strings";

afterEach(() => {
  cleanup();
  forgetToken();
  window.location.hash = "";
  vi.unstubAllGlobals();
});

const id = "0b6f3f0e-4b1a-4c43-9d6e-2f6c2f0a9b11";
const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }));
const mbz = new File(["backup bytes"], "course.mbz");
const imported = {
  package: { id, slug: "intro-course", current: null },
  ok: false,
  sections: 2,
  activities: 3,
  report: [
    { kind: "not_imported", place: "week 1, quiz 4", message: "This type is not supported." },
    { kind: "problem", place: "week 2", message: "A table could not be read." },
  ],
};

type Answer = (url: string, init?: RequestInit) => Promise<Response>;

async function open(posted: () => Promise<Response>) {
  const fetchFn = vi.fn<Answer>((url, init) => {
    if (url === "../lti/session") return json({ csrf_token: "t", launch: {} });
    return init?.method === "POST" ? posted() : json({ packages: [] });
  });
  vi.stubGlobal("fetch", fetchFn);
  render(<App />);
  await screen.findByRole("button", { name: strings.importButton });
  return fetchFn;
}

function fillIn(name: string, file: File | null) {
  fireEvent.change(screen.getByLabelText(strings.importName), { target: { value: name } });
  if (file !== null) {
    Object.defineProperty(screen.getByLabelText(strings.importFile), "files", {
      configurable: true,
      value: [file],
    });
  }
  fireEvent.click(screen.getByRole("button", { name: strings.importButton }));
}

const posts = (fetchFn: { mock: { calls: Parameters<Answer>[] } }) =>
  fetchFn.mock.calls.filter(([, init]) => init?.method === "POST");

test("the backup is sent with the CSRF token and the report is shown with a link", async () => {
  const fetchFn = await open(() => json(imported, 201));
  fillIn("", mbz);
  const link = await screen.findByRole("link", { name: strings.importOpen });
  expect(link.getAttribute("href")).toBe(`#/packages/${id}`);
  const [url, init] = posts(fetchFn)[0] ?? [];
  expect(url).toBe("../api/imports");
  expect(init?.body).toBe(mbz);
  expect((init?.headers as Record<string, string>)[CSRF_HEADER]).toBe("t");
  const done = fill(strings.importDone, { name: "intro-course", sections: 2, activities: 3 });
  expect(screen.getByText(done)).toBeTruthy();
  expect(screen.getByText(strings.importHasProblems)).toBeTruthy();
  expect(screen.getByText(/This type is not supported\./).textContent).toContain(
    strings.importKindNotImported,
  );
});

test("a name, when given, is sent as the slug", async () => {
  const fetchFn = await open(() => json({ ...imported, ok: true, report: [] }, 201));
  fillIn(" my-course ", mbz);
  await screen.findByRole("link", { name: strings.importOpen });
  expect(posts(fetchFn)[0]?.[0]).toBe("../api/imports?slug=my-course");
  expect(screen.queryByText(strings.importHasProblems)).toBeNull();
});

test("a refusal shows what the server said and keeps the name", async () => {
  await open(() => json({ error: "slug_taken", message: "Choose another name." }, 409));
  fillIn("intro-course", mbz);
  expect((await screen.findByRole("alert")).textContent).toBe("Choose another name.");
  expect((screen.getByLabelText(strings.importName) as HTMLInputElement).value).toBe(
    "intro-course",
  );
});

test("nothing is sent without a file", async () => {
  const fetchFn = await open(() => json({}, 201));
  fillIn("intro-course", null);
  expect((await screen.findByRole("alert")).textContent).toBe(strings.importMissing);
  expect(posts(fetchFn)).toHaveLength(0);
});

test("the list above is read again, and the report stays", async () => {
  let made = false;
  const fetchFn = vi.fn<Answer>((url, init) => {
    if (url === "../lti/session") return json({ csrf_token: "t", launch: {} });
    if (init?.method === "POST") {
      made = true;
      return json(imported, 201);
    }
    return json({ packages: made ? [imported.package] : [] });
  });
  vi.stubGlobal("fetch", fetchFn);
  render(<App />);
  await screen.findByRole("button", { name: strings.importButton });
  fillIn("", mbz);
  await screen.findByRole("rowheader", { name: "intro-course" });
  expect(screen.getByRole("link", { name: strings.importOpen })).toBeTruthy();
});
