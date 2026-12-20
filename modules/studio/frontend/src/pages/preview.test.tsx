import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { App } from "../App";
import { parse } from "../router";
import { FRAME_STYLE } from "../previewFrame";
import { fill, strings } from "../strings";

afterEach(() => {
  cleanup();
  window.location.hash = "";
  vi.unstubAllGlobals();
});

const id = "0b6f3f0e-4b1a-4c43-9d6e-2f6c2f0a9b11";
const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }));
const activity = (over: Record<string, unknown> = {}) => ({
  idnumber: "a1",
  type: "page",
  title: "Welcome",
  html: "<p>Hello</p>",
  problems: [],
  removed: [],
  ...over,
});
const preview = (activities: unknown[]) => ({
  package_id: id,
  section: { number: 2, title: "Basics" },
  activities,
});

function open(body: unknown, status = 200) {
  window.location.hash = `#/packages/${id}/weeks/2`;
  const fetchFn = vi.fn<(...args: unknown[]) => Promise<Response>>(() => json(body, status));
  vi.stubGlobal("fetch", fetchFn);
  render(<App />);
  return fetchFn;
}

test("a week opens from its address and asks the service for that week", async () => {
  expect(parse(`#/packages/${id}/weeks/2`)).toEqual({ page: "week", id, week: 2 });
  for (const bad of ["0", "02", "-1", "x", "1/2", "9999999"]) {
    expect(parse(`#/packages/${id}/weeks/${bad}`)).toEqual({ page: "missing" });
  }
  const fetchFn = open(preview([activity()]));
  expect(
    await screen.findByRole("heading", {
      name: fill(strings.previewTitle, { number: 2, title: "Basics" }),
    }),
  ).toBeTruthy();
  expect(fetchFn.mock.calls[0]?.[0]).toBe(`../api/packages/${id}/preview/2`);
  expect(screen.getByText(strings.previewApprox)).toBeTruthy();
});

test("each activity is shown in a frame that runs no script, with a title naming the item", async () => {
  open(preview([activity({ html: "<p>Hello</p><script>x()</script>" })]));
  const frame = (await screen.findByTitle(
    fill(strings.previewFrameTitle, { title: "Welcome" }),
  )) as HTMLIFrameElement;
  expect(frame.getAttribute("sandbox")).toBe("");
  expect(frame.getAttribute("srcdoc")).toContain("<p>Hello</p>");
  // The one style block the pages' content security policy allows (SEC-05; studio/web.py holds its hash).
  expect(frame.getAttribute("srcdoc")).toContain(FRAME_STYLE);
  expect(frame.getAttribute("allow-scripts")).toBeNull();
});

test("problems say what is wrong and what to do, with the row when there is one; removed parts are named", async () => {
  open(
    preview([
      activity({
        problems: [
          {
            code: "points",
            message: "The points do not add up.",
            fix_hint: "Make them 100.",
            row: 3,
          },
          { code: "body_missing", message: "The file is missing.", fix_hint: "Add it.", row: null },
        ],
        removed: ["script", "onclick attribute"],
      }),
    ]),
  );
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Row 3: The points do not add up. Make them 100.");
  expect(alert.textContent).toContain("The file is missing. Add it.");
  expect(
    screen.getByText(fill(strings.removedNote, { names: "script, onclick attribute" })),
  ).toBeTruthy();
});

test("an activity with no text says so and has no frame; an empty week and a refusal say what to do", async () => {
  open(preview([activity({ html: "" })]));
  expect(await screen.findByText(strings.previewNoBody)).toBeTruthy();
  expect(screen.queryByTitle(/Preview of/)).toBeNull();
  cleanup();
  open(preview([]));
  expect(await screen.findByText(strings.previewEmpty)).toBeTruthy();
  cleanup();
  open({ error: "section_not_found", message: "This package has no week 2." }, 404);
  expect((await screen.findByRole("alert")).textContent).toBe("This package has no week 2.");
});

test("the outline links to the preview of each week", async () => {
  window.location.hash = `#/packages/${id}/outline`;
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      json({
        package_id: id,
        sections: [{ number: 2, title: "Basics", idnumber: null, activities: [] }],
      }),
    ),
  );
  render(<App />);
  const link = await screen.findByRole("link", { name: fill(strings.previewWeek, { number: 2 }) });
  expect(link.getAttribute("href")).toBe(`#/packages/${id}/weeks/2`);
});
