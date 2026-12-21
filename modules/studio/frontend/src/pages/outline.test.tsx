import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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
const activity = (n: number, type = "page", points: number | null = null) => ({
  type,
  idnumber: `a${n}`,
  title: `Item ${n}`,
  points,
});
const outline = {
  package_id: id,
  sections: [
    {
      number: 1,
      title: "Start",
      idnumber: "w1",
      activities: [activity(1), activity(2), activity(3, "assign", 10)],
    },
    { number: 2, title: "Empty week", idnumber: null, activities: [] },
  ],
};

function open(body: unknown = outline, status = 200) {
  window.location.hash = `#/packages/${id}/outline`;
  const fetchFn = vi.fn<(...args: unknown[]) => Promise<Response>>(() => json(body, status));
  vi.stubGlobal("fetch", fetchFn);
  render(<App />);
  return fetchFn;
}

const titles = () =>
  screen.getAllByRole("listitem").map((li) => li.querySelector("strong")?.textContent);

test("the outline lists each week with its activities, kind and points, and says when a week is empty", async () => {
  const fetchFn = open();
  expect(await screen.findByRole("heading", { name: "Section 1: Start" })).toBeTruthy();
  expect(fetchFn.mock.calls[0]?.[0]).toBe(`../api/packages/${id}/outline`);
  expect(titles()).toEqual(["Item 1", "Item 2", "Item 3"]);
  expect(screen.getByText(/assign, a3, 10 points/)).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Section 2: Empty week" })).toBeTruthy();
  expect(screen.getByText(strings.weekEmpty)).toBeTruthy();
});

test("a package with no weeks, and a refusal, say what to do next", async () => {
  open({ package_id: id, sections: [] });
  expect(await screen.findByText(strings.outlineEmpty)).toBeTruthy();
  cleanup();
  open({ error: "package_unreadable", message: "Fix course.yaml." }, 422);
  expect((await screen.findByRole("alert")).textContent).toBe("Fix course.yaml.");
});

test("the package page links to its outline only when it has a version", async () => {
  window.location.hash = `#/packages/${id}`;
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      json({
        id,
        slug: "p",
        created_at: "2026-12-01T00:00:00Z",
        current: { number: 1, content_hash: "h", created_at: "2026-12-01T00:00:00Z" },
      }),
    ),
  );
  render(<App />);
  const link = await screen.findByRole("link", { name: strings.openOutline });
  expect(link.getAttribute("href")).toBe(`#/packages/${id}/outline`);
});

test("Up and Down buttons, named by the item, move it with the keyboard and announce the new place", async () => {
  open();
  await screen.findByRole("heading", { name: "Section 1: Start" });
  const down = screen.getByRole("button", { name: fill(strings.moveDown, { title: "Item 1" }) });
  down.focus();
  fireEvent.click(down);
  expect(titles()).toEqual(["Item 2", "Item 1", "Item 3"]);
  expect(
    screen.getByText(fill(strings.moved, { title: "Item 1", place: 2, total: 3 })),
  ).toBeTruthy();
  // The pressed button keeps keyboard focus, so a second press needs no search.
  await waitFor(() =>
    expect(document.activeElement?.getAttribute("aria-label")).toBe(
      fill(strings.moveDown, { title: "Item 1" }),
    ),
  );
  expect(screen.getByText(strings.orderNotSaved)).toBeTruthy();
});

test("the first item cannot go up and the last cannot go down; at the end focus moves to the other button", async () => {
  open();
  await screen.findByRole("heading", { name: "Section 1: Start" });
  const items = screen.getAllByRole("listitem");
  const up = (i: number) =>
    within(items[i] as HTMLElement).getByRole("button", { name: /up$/ }) as HTMLButtonElement;
  const down = (i: number) =>
    within(items[i] as HTMLElement).getByRole("button", { name: /down$/ }) as HTMLButtonElement;
  expect(up(0).disabled).toBe(true);
  expect(down(2).disabled).toBe(true);
  fireEvent.click(down(1)); // Item 2 goes to the end
  await waitFor(() => expect(titles()).toEqual(["Item 1", "Item 3", "Item 2"]));
  await waitFor(() =>
    expect(document.activeElement?.getAttribute("aria-label")).toBe(
      fill(strings.moveUp, { title: "Item 2" }),
    ),
  );
});

test("the first order can be put back, and nothing is sent to the server", async () => {
  const fetchFn = open();
  await screen.findByRole("heading", { name: "Section 1: Start" });
  fireEvent.click(screen.getByRole("button", { name: fill(strings.moveUp, { title: "Item 3" }) }));
  expect(titles()).toEqual(["Item 1", "Item 3", "Item 2"]);
  fireEvent.click(screen.getByRole("button", { name: strings.resetOrder }));
  expect(titles()).toEqual(["Item 1", "Item 2", "Item 3"]);
  expect(screen.queryByText(strings.orderNotSaved)).toBeNull();
  expect(screen.getByText(strings.orderReset)).toBeTruthy();
  // The button is gone, so focus goes to the message that says what happened (UI-03).
  expect(document.activeElement).toBe(screen.getByText(strings.orderReset));
  expect(fetchFn).toHaveBeenCalledTimes(1); // only the read of the outline
});
