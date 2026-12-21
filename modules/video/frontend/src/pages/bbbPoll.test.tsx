import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { StatusList } from "./StatusList";
import { strings } from "../strings";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }));

/** The lesson list and the poll time come from two routes; each test says what the poll route answers. */
function stub(poll: () => Promise<Response>) {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) => (String(url).includes("bbb-poll") ? poll() : json({ lessons: [] }))),
  );
}

test("the list says when BigBlueButton was last checked", async () => {
  stub(() => json({ last_poll: "2026-12-19T10:30:00+00:00" }));
  render(<StatusList />);
  const note = await screen.findByText(new RegExp(strings.bbbPollLast));
  expect(note.textContent).toContain("2026");
});

test("before the first poll it says nothing has been checked yet", async () => {
  stub(() => json({ last_poll: null }));
  render(<StatusList />);
  expect(await screen.findByText(strings.bbbPollNever)).toBeTruthy();
});

test("a poll route that fails leaves the lesson list working and shows no poll line", async () => {
  stub(() => json({ error: "x", message: "x" }, 500));
  render(<StatusList />);
  expect(await screen.findByText(strings.lessonsEmpty)).toBeTruthy();
  expect(screen.queryByText(new RegExp(strings.bbbPollLast))).toBeNull();
  expect(screen.queryByText(strings.bbbPollNever)).toBeNull();
});
