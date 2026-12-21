import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { App } from "./App";
import { strings } from "./strings";

afterEach(() => {
  cleanup();
  window.location.hash = "";
  vi.unstubAllGlobals();
});

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }));
const id = "0b6f3f0e-4b1a-4c43-9d6e-2f6c2f0a9b11";
const item = {
  id,
  slug: "intro-python",
  created_at: "2026-12-10T08:00:00Z",
  current: { number: 3, content_hash: "h", created_at: "2026-12-12T09:30:00Z" },
};

test("the page has a title, a menu, a main area and a link to skip to it", () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise(() => {})),
  );
  render(<App />);
  expect(screen.getByRole("heading", { level: 1, name: strings.appName })).toBeTruthy();
  expect(screen.getByRole("main")).toBeTruthy();
  expect(screen.getByRole("link", { name: strings.skipToContent }).getAttribute("href")).toBe(
    "#content",
  );
});

test("the skip link moves focus to the content and keeps the page's address", () => {
  window.location.hash = `#/packages/${id}`;
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise(() => {})),
  );
  render(<App />);
  const followed = fireEvent.click(screen.getByRole("link", { name: strings.skipToContent }));
  expect(followed).toBe(false); // the browser must not change the address: the router would read it
  expect(document.activeElement).toBe(screen.getByRole("main"));
  expect(window.location.hash).toBe(`#/packages/${id}`);
});

test("the list shows each package with its version and saved time, and a labelled Open link", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => json({ packages: [item, { ...item, id: "x", slug: "empty", current: null }] })),
  );
  render(<App />);
  expect(await screen.findByRole("rowheader", { name: "intro-python" })).toBeTruthy();
  expect(screen.getByText("Version 3")).toBeTruthy();
  expect(screen.getByText("2026-12-12 09:30 UTC")).toBeTruthy();
  expect(screen.getByText(strings.noVersion)).toBeTruthy();
  const open = screen.getByRole("link", { name: `${strings.open} intro-python` });
  expect(open.getAttribute("href")).toBe(`#/packages/${id}`);
});

test("an empty course says what to do next", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => json({ packages: [] })),
  );
  render(<App />);
  expect(await screen.findByText(strings.packagesEmpty)).toBeTruthy();
});

test("a refusal shows the service's words as an alert", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => json({ error: "session_ended", message: "Open Studio again." }, 401)),
  );
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toBe("Open Studio again.");
});

test("a package opens with its version and a download link only when it has a version", async () => {
  window.location.hash = `#/packages/${id}`;
  vi.stubGlobal(
    "fetch",
    vi.fn(() => json(item)),
  );
  render(<App />);
  const link = await screen.findByRole("link", { name: strings.download });
  expect(link.getAttribute("href")).toBe(`../api/packages/${id}/export`);
  cleanup();
  vi.stubGlobal(
    "fetch",
    vi.fn(() => json({ ...item, current: null })),
  );
  render(<App />);
  await waitFor(() => expect(screen.getByText(strings.noVersion)).toBeTruthy());
  expect(screen.queryByRole("link", { name: strings.download })).toBeNull();
});

test("an unknown address says what to do next", () => {
  window.location.hash = "#/nope";
  render(<App />);
  expect(screen.getByText(strings.notFound)).toBeTruthy();
});

test("going straight to another package's address shows that package, not the first", async () => {
  const other = "1c7f3f0e-4b1a-4c43-9d6e-2f6c2f0a9b22";
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) =>
      json(url.includes(other) ? { ...item, id: other, slug: "second" } : item),
    ),
  );
  window.location.hash = `#/packages/${id}`;
  render(<App />);
  expect(await screen.findByRole("heading", { name: /intro-python/ })).toBeTruthy();
  window.location.hash = `#/packages/${other}`;
  expect(await screen.findByRole("heading", { name: /second/ })).toBeTruthy();
  expect(screen.queryByRole("heading", { name: /intro-python/ })).toBeNull();
});

test("following a link to another page moves focus to the content, not on the first load", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise(() => {})),
  );
  render(<App />);
  expect(document.activeElement).not.toBe(screen.getByRole("main"));
  window.location.hash = `#/packages/${id}`;
  await vi.waitFor(() => expect(document.activeElement).toBe(screen.getByRole("main")));
});
