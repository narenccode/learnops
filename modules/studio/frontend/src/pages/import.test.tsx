import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { App } from "../App";
import { CSRF_HEADER, forgetToken } from "../api";
import { fill, strings } from "../strings";

afterEach(() => {
  cleanup();
  forgetToken();
  window.location.hash = "";
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const id = "0b6f3f0e-4b1a-4c43-9d6e-2f6c2f0a9b11";
const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }));
const mbz = new File(["backup bytes"], "course.mbz");
const result = {
  package: { id, slug: "intro-course" },
  ok: false,
  sections: 2,
  activities: 3,
  report: [
    { kind: "not_imported", place: "week 1, quiz 4", message: "This type is not supported." },
    { kind: "problem", place: "week 2", message: "A table could not be read." },
  ],
};
const jobId = "5a1c9e0d-3b7f-4a2e-8c11-9d4f6b2e7a30";
const queued = { id: jobId, state: "queued" };
const job = (state: string, more: object = {}) => ({
  id: jobId,
  state,
  messages: [],
  result: null,
  ...more,
});
const done = job("done", { result });

type Answer = (url: string, init?: RequestInit) => Promise<Response>;

/** The page with a service that answers the upload with `posted` and each reading of the job with `read`. */
async function open(
  posted: () => Promise<Response> = () => json(queued, 202),
  read: () => Promise<Response> = () => json(done),
  packages: () => unknown[] = () => [],
) {
  const fetchFn = vi.fn<Answer>((url, init) => {
    if (url === "../lti/session") return json({ csrf_token: "t", launch: {} });
    if (init?.method === "POST") return posted();
    return url === `../api/imports/${jobId}` ? read() : json({ packages: packages() });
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
const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
const button = () =>
  screen.getByRole("button", { name: strings.importButton }) as HTMLButtonElement;

test("the backup is sent with the CSRF token and the report is shown with a link", async () => {
  const fetchFn = await open();
  fillIn("", mbz);
  const link = await screen.findByRole("link", { name: strings.importOpen });
  expect(link.getAttribute("href")).toBe(`#/packages/${id}`);
  const [url, init] = posts(fetchFn)[0] ?? [];
  expect(url).toBe("../api/imports");
  expect(init?.body).toBe(mbz);
  expect((init?.headers as Record<string, string>)[CSRF_HEADER]).toBe("t");
  const said = fill(strings.importDone, { name: "intro-course", sections: 2, activities: 3 });
  expect(screen.getByText(said)).toBeTruthy();
  expect(screen.getByText(strings.importHasProblems)).toBeTruthy();
  expect(screen.getByText(/This type is not supported\./).textContent).toContain(
    strings.importKindNotImported,
  );
});

test("a waiting import is read again until it is done, and then no more", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const answers = [job("queued"), job("running"), done];
  let reads = 0;
  await open(undefined, () => json(answers[Math.min(reads++, 2)]));
  fillIn("", mbz);
  await screen.findByText(strings.importQueued);
  expect(button().disabled).toBe(true);
  await wait(3000);
  expect(await screen.findByText(strings.importRunning)).toBeTruthy();
  await wait(3000);
  await screen.findByRole("link", { name: strings.importOpen });
  expect(button().disabled).toBe(false);
  await wait(30000);
  expect(reads).toBe(3);
});

test("a failed import says why and keeps the name", async () => {
  await open(undefined, () => json(job("failed", { messages: ["Choose another name."] })));
  fillIn("intro-course", mbz);
  expect((await screen.findByRole("alert")).textContent).toBe("Choose another name.");
  expect((screen.getByLabelText(strings.importName) as HTMLInputElement).value).toBe(
    "intro-course",
  );
  expect(button().disabled).toBe(false);
});

test("a reading that fails is tried again, and after five the page says so", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let reads = 0;
  await open(undefined, () => {
    reads += 1;
    return json({ error: "database_unavailable", message: "Try again later." }, 503);
  });
  fillIn("", mbz);
  await screen.findByText(strings.importQueued);
  await wait(30000);
  expect((await screen.findByRole("alert")).textContent).toBe("Try again later.");
  expect(reads).toBe(5);
});

test("a name, when given, is sent as the slug", async () => {
  const fetchFn = await open(undefined, () =>
    json(job("done", { result: { ...result, ok: true, report: [] } })),
  );
  fillIn(" my-course ", mbz);
  await screen.findByRole("link", { name: strings.importOpen });
  expect(posts(fetchFn)[0]?.[0]).toBe("../api/imports?slug=my-course");
  expect(screen.queryByText(strings.importHasProblems)).toBeNull();
});

test("a refused upload shows what the server said", async () => {
  await open(() => json({ error: "upload_too_large", message: "The file is too large." }, 413));
  fillIn("", mbz);
  expect((await screen.findByRole("alert")).textContent).toBe("The file is too large.");
});

test("nothing is sent without a file", async () => {
  const fetchFn = await open();
  fillIn("intro-course", null);
  expect((await screen.findByRole("alert")).textContent).toBe(strings.importMissing);
  expect(posts(fetchFn)).toHaveLength(0);
});

test("the list above is read again when the import is done, and the report stays", async () => {
  let made = false;
  await open(
    undefined,
    () => {
      made = true;
      return json(done);
    },
    () => (made ? [{ ...result.package, current: null }] : []),
  );
  fillIn("", mbz);
  await screen.findByRole("rowheader", { name: "intro-course" });
  expect(screen.getByRole("link", { name: strings.importOpen })).toBeTruthy();
});
