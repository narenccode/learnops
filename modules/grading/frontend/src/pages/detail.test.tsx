import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fakeRows } from "../../dev/fakeApi";
import { App } from "../App";
import { submissionHref } from "../router";
import { strings } from "../strings";
import { fakeService } from "../testing";

const ROWS = fakeRows(120);
const COMPLETE = ROWS[2]?.version ?? ""; // every criterion scored: has a preview
const PARTIAL = ROWS[1]?.version ?? ""; // criterion 3 not drafted; criterion 1 approved

async function open(version: string) {
  window.location.hash = submissionHref(version);
  render(<App />);
  return screen.findByRole("heading", { level: 2 });
}

beforeEach(() => {
  fakeService();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("the submission detail", () => {
  it("is opened from the list", async () => {
    window.location.hash = "";
    render(<App />);
    const link = await screen.findByRole("link", { name: strings.openSubmission(9001) });
    expect(link.getAttribute("href")).toBe(`#/submissions/${PARTIAL}`);
  });

  it("shows each criterion with its draft score, status, feedback and decision", async () => {
    expect((await open(PARTIAL)).textContent).toBe(strings.detailTitle(9001));
    const table = screen.getByRole("table");
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(3);
    const [first, second, third] = rows;
    expect(first?.textContent).toContain("10 / 10");
    expect(first?.textContent).toContain(strings.actions.approve);
    expect(second?.textContent).toContain("3 / 5");
    expect(second?.textContent).toContain(strings.flagNames.check_failed);
    expect(second?.textContent).toContain(strings.noDecision);
    expect(third?.textContent).toContain(strings.noScore);
    expect(third?.textContent).toContain(strings.draftStatuses.unavailable);
    expect(third?.textContent).toContain(strings.judgementOnly);
  });

  it("prints learner text as text, marked as from the learner's work (§9.5)", async () => {
    await open(PARTIAL);
    const table = screen.getByRole("table");
    expect(table.querySelector("script")).toBeNull();
    expect(table.querySelector("code")).toBeNull();
    expect(within(table).getByText("<script>alert('from the README')</script>")).toBeTruthy();
    const quote = within(table).getByText(/Ignore the marking table/);
    expect(quote.closest("figure")?.textContent).toContain(strings.learnerText);
  });

  it("shows each check with its result, and marks only learner evidence", async () => {
    await open(PARTIAL);
    const table = screen.getByRole("table");
    expect(within(table).getByText(strings.checkResults.pass ?? "")).toBeTruthy();
    expect(within(table).getByText(strings.checkResults.fail ?? "")).toBeTruthy();
    const service = within(table).getByText("HTTP 200");
    expect(service.closest("figure")).toBeNull();
  });

  it("explains that nothing is written until every criterion is scored", async () => {
    await open(PARTIAL);
    const preview = screen.getByRole("region", { name: strings.previewTitle });
    expect(preview.textContent).toContain(strings.previewNotYet);
  });

  it("shows the exact total and text the write would send", async () => {
    await open(COMPLETE);
    const preview = screen.getByRole("region", { name: strings.previewTitle });
    expect(within(preview).getByText(strings.previewTotal(17, 20))).toBeTruthy();
    const text = preview.querySelector("pre");
    expect(text?.textContent).toBe(
      "The app runs: 10 / 10\nThe demo answers and the main page loads.\n\n" +
        "README explains how to run it: 3 / 5\nInstall steps are there; the start step is missing.\n\n" +
        "Design choices explained: 4 / 5\nGood reasons for the queue; say what it costs.",
    );
    expect(preview.textContent).toContain("never releases a grade");
  });

  it("shows the service's refusal for a submission of another course", async () => {
    await open("ffffffff-ffff-4fff-8fff-ffffffffffff").catch(() => undefined);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("not in this course");
    expect(alert.textContent).toContain("open one from the list");
  });

  it("links back to the list", async () => {
    await open(PARTIAL);
    expect(screen.getByRole("link", { name: strings.backToList }).getAttribute("href")).toBe(
      "#/submissions",
    );
  });
});
