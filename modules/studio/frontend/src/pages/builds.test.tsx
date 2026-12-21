import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { App } from "../App";
import { CSRF_HEADER, forgetToken } from "../api";
import { parse } from "../router";
import { fill, strings } from "../strings";
import type { Build } from "../types";

afterEach(() => {
  cleanup();
  forgetToken();
  window.location.hash = "";
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const id = "0b6f3f0e-4b1a-4c43-9d6e-2f6c2f0a9b11";
const list = `../api/packages/${id}/builds`;
const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }));

const build = (n: number, over: Partial<Build> = {}): Build => ({
  id: `b${n}`,
  package_id: id,
  version: n,
  mode: "full",
  state: "generated",
  restore_state: "passed",
  messages: [],
  restore_message: null,
  downloadable: true,
  created_at: `2026-12-0${n}T10:00:00Z`,
  ...over,
});

type Answer = (url: string, init?: RequestInit) => Promise<Response>;

function open(answer: Answer) {
  window.location.hash = `#/packages/${id}/builds`;
  const fetchFn = vi.fn<Answer>((url, init) =>
    url === "../lti/session" ? json({ csrf_token: "t", launch: {} }) : answer(url, init),
  );
  vi.stubGlobal("fetch", fetchFn);
  render(<App />);
  return fetchFn;
}

const downloads = () =>
  screen.queryAllByRole("link", { name: /^Download version/ }).map((a) => a.getAttribute("href"));

test("the builds of a package have their own address", () => {
  expect(parse(`#/packages/${id}/builds`)).toEqual({ page: "builds", id });
  expect(parse("#/packages/nope/builds")).toEqual({ page: "missing" });
});

test("the history shows each version, what happened to it, and a link only when allowed", async () => {
  open(() =>
    json({
      builds: [
        build(4, { restore_state: "pending" }),
        build(3, { restore_state: "failed", restore_message: "Bad file.", downloadable: false }),
        build(2, { state: "failed", messages: ["Week 1 has no guide."], downloadable: false }),
        build(1),
      ],
      next_before: null,
    }),
  );
  expect(await screen.findByRole("heading", { name: /^Version 4/ })).toBeTruthy();
  expect(screen.getByText(strings.buildUntested)).toBeTruthy();
  expect(screen.getByText(fill(strings.buildRestoreFailed, { message: "Bad file." }))).toBeTruthy();
  expect(screen.getByText(strings.buildFailed)).toBeTruthy();
  expect(screen.getByText("Week 1 has no guide.")).toBeTruthy();
  expect(screen.getByText(strings.buildPassed)).toBeTruthy();
  expect(downloads()).toEqual(["../api/builds/b4/download", "../api/builds/b1/download"]);
});

test("Build asks for a full build with the CSRF token and shows it waiting", async () => {
  const queued = build(1, { state: "queued", restore_state: "pending", downloadable: false });
  const fetchFn = open((_url, init) =>
    init?.method === "POST" ? json(queued, 201) : json({ builds: [], next_before: null }),
  );
  await screen.findByText(strings.buildsEmpty);
  fireEvent.click(screen.getByRole("button", { name: strings.buildNow }));
  expect(await screen.findByText(strings.buildQueued)).toBeTruthy();
  const post = fetchFn.mock.calls.find(([, init]) => init?.method === "POST");
  expect(post?.[0]).toBe(list);
  expect(post?.[1]?.body).toBe('{"mode":"full"}');
  expect((post?.[1]?.headers as Record<string, string>)[CSRF_HEADER]).toBe("t");
});

test("a waiting build is checked again until it finishes, and then no more", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let reads = 0;
  open(() => {
    reads += 1;
    const waiting = build(1, { state: "running", downloadable: false });
    return json({ builds: [reads === 1 ? waiting : build(1)], next_before: null });
  });
  await screen.findByText(strings.buildRunning);
  await act(() => vi.advanceTimersByTimeAsync(3000));
  expect(await screen.findByText(strings.buildPassed)).toBeTruthy();
  await act(() => vi.advanceTimersByTimeAsync(30000));
  expect(reads).toBe(2);
});

test("a refused build request shows what the server said and keeps the history", async () => {
  open((_url, init) =>
    init?.method === "POST"
      ? json({ error: "x", message: "Save a version first." }, 409)
      : json({ builds: [build(1)], next_before: null }),
  );
  await screen.findByRole("heading", { name: /^Version 1/ });
  fireEvent.click(screen.getByRole("button", { name: strings.buildNow }));
  expect((await screen.findByRole("alert")).textContent).toBe("Save a version first.");
  expect(downloads()).toHaveLength(1);
});

test("older builds are read a page at a time", async () => {
  open((url) =>
    url.endsWith("?before=b2")
      ? json({ builds: [build(1)], next_before: null })
      : json({ builds: [build(2)], next_before: "b2" }),
  );
  fireEvent.click(await screen.findByRole("button", { name: strings.buildsOlder }));
  await waitFor(() => expect(downloads()).toHaveLength(2));
  expect(screen.queryByRole("button", { name: strings.buildsOlder })).toBeNull();
});

test("a history that cannot be read says so", async () => {
  open(() => json({ error: "x", message: "The database is not reachable." }, 503));
  expect((await screen.findByRole("alert")).textContent).toBe("The database is not reachable.");
  expect(screen.queryByText(strings.buildsEmpty)).toBeNull();
});

test("focus comes back to Build after the request, which disables it", async () => {
  const queued = build(1, { state: "queued", restore_state: "pending", downloadable: false });
  open((_url, init) =>
    init?.method === "POST" ? json(queued, 201) : json({ builds: [], next_before: null }),
  );
  await screen.findByText(strings.buildsEmpty);
  const button = screen.getByRole("button", { name: strings.buildNow });
  button.focus();
  fireEvent.click(button);
  loseFocus(); // a browser drops focus from a disabled button; jsdom does not
  await waitFor(() => expect(document.activeElement).toBe(button));
});

function loseFocus() {
  const other = document.body.appendChild(document.createElement("button"));
  other.focus();
  other.remove();
}
