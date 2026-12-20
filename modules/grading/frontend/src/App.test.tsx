import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { answer, fakeRows } from "../dev/fakeApi";
import { App } from "./App";
import { strings } from "./strings";

// The pages against the same fake the dev server uses: made-up data only.
function fakeService(role = "mentor", rows?: number) {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) => {
      const path = url.replace(/^\.\.\//, "/");
      const found =
        rows !== undefined && path.startsWith("/api/courses/")
          ? {
              status: 200,
              body: { page: 1, page_size: 50, total: rows, submissions: fakeRows(rows) },
            }
          : answer(path, role);
      if (found === null) return Promise.reject(new TypeError("not faked"));
      return Promise.resolve(
        new Response(JSON.stringify(found.body), {
          status: found.status,
          headers: { "Content-Type": "application/json" },
        }),
      );
    }),
  );
}

beforeEach(() => {
  window.location.hash = "";
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("the submissions list", () => {
  it("shows the course and the first 50 submissions, with their states", async () => {
    fakeService();
    render(<App />);
    expect(await screen.findByText("Demo course (test data)")).toBeTruthy();
    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("row")).toHaveLength(51); // the heading row and 50
    expect(screen.getByText("Showing 1 to 50 of 120 submissions.")).toBeTruthy();
    expect(within(table).getByText("Moodle user 9000")).toBeTruthy();
    expect(within(table).getAllByText(strings.states.in_review ?? "").length).toBeGreaterThan(0);
  });

  it("prints an assignment idnumber with markup as text, never as HTML (§9.5)", async () => {
    fakeService();
    render(<App />);
    const table = await screen.findByRole("table");
    expect(within(table).getByText("<b>demo-project</b>")).toBeTruthy();
    expect(table.querySelector("b")).toBeNull();
  });

  it("marks what needs attention and a draft that is unavailable", async () => {
    fakeService();
    render(<App />);
    const table = await screen.findByRole("table");
    expect(within(table).getAllByText("1 flagged").length).toBeGreaterThan(0);
    expect(
      within(table).getAllByText(strings.draftStatus.unavailable ?? "").length,
    ).toBeGreaterThan(0);
    expect(within(table).getAllByLabelText(strings.noDraftTotalLabel).length).toBeGreaterThan(0);
  });

  it("links the next page, and page 3 links back but not on", async () => {
    fakeService();
    render(<App />);
    expect((await screen.findByRole("link", { name: strings.nextPage })).getAttribute("href")).toBe(
      "#/submissions/page/2",
    );
    cleanup();
    window.location.hash = "#/submissions/page/3";
    render(<App />);
    expect(await screen.findByText("Showing 101 to 120 of 120 submissions.")).toBeTruthy();
    expect(screen.getByRole("link", { name: strings.previousPage })).toBeTruthy();
    expect(screen.queryByRole("link", { name: strings.nextPage })).toBeNull();
  });

  it("says what to do when there are no submissions yet", async () => {
    fakeService("mentor", 0);
    render(<App />);
    expect(await screen.findByText(strings.submissionsEmpty)).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("shows a state it does not know by its name", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) =>
        Promise.resolve(
          new Response(
            JSON.stringify(
              url.endsWith("session")
                ? { role: "mentor", course: { id: "6", title: null } }
                : {
                    page: 1,
                    page_size: 50,
                    total: 1,
                    submissions: [{ ...fakeRows(1)[0], state: "some_new_state" }],
                  },
            ),
            { status: 200 },
          ),
        ),
      ),
    );
    render(<App />);
    expect(await screen.findByText("some_new_state")).toBeTruthy();
  });
});

describe("refusals", () => {
  it("shows a learner only the service's refusal and what to do (EXT-07, UI-05)", async () => {
    fakeService("learner");
    render(<App />);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("not available in this version");
    expect(alert.textContent).toContain("Mentors and administrators");
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.queryByRole("navigation")).toBeNull();
  });

  it("shows a missing page for an unknown address", async () => {
    fakeService();
    window.location.hash = "#/nowhere";
    render(<App />);
    expect(await screen.findByText(strings.notFound)).toBeTruthy();
  });
});
