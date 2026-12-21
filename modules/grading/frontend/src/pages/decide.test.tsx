import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { FAKE_CSRF, fakeRows } from "../../dev/fakeApi";
import { App } from "../App";
import { submissionHref } from "../router";
import { strings } from "../strings";
import { fakeService, type SentRequest } from "../testing";

const ROWS = fakeRows(120);
const PARTIAL = ROWS[1]?.version ?? ""; // flagged criterion 2, undrafted criterion 3
const CLEAN = ROWS[4]?.version ?? ""; // every draft ready, nothing decided
const WRITTEN = ROWS[10]?.version ?? ""; // state "written": past review
const NO_DRAFT = ROWS[8]?.version ?? ""; // the AI could not draft it: the draft set is unavailable
const SET_OF_PARTIAL = "11111111-0000-4000-8000-000000000002";

let sent: SentRequest[];

async function open(version: string) {
  window.location.hash = submissionHref(version);
  render(<App />);
  await screen.findByRole("heading", { level: 2 });
}

function posts() {
  return sent.filter((request) => request.method === "POST");
}

function row(name: string) {
  const header = screen.getByRole("rowheader", { name: new RegExp(name) });
  const found = header.closest("tr");
  if (found === null) throw new Error("no row");
  return within(found);
}

beforeEach(() => {
  sent = fakeService();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("deciding one criterion", () => {
  it("approves with the CSRF token and the decision it replaces, then shows it", async () => {
    await open(PARTIAL);
    fireEvent.click(screen.getByRole("button", { name: strings.approveLabel("The app runs") }));
    expect((await screen.findByRole("status")).textContent).toBe(
      strings.decisionSaved("The app runs"),
    );
    const [post] = posts();
    expect(post?.path).toBe(`/api/courses/6/submissions/${PARTIAL}/criteria/1/approve`);
    expect(post?.headers["x-learnops-csrf"]).toBe(FAKE_CSRF);
    expect(post?.body).toEqual({ based_on_event_id: null, draft_set: SET_OF_PARTIAL });
    await waitFor(() => {
      expect(row("The app runs").getByText(/Approved: 10 \/ 10/)).toBeTruthy();
    });
  });

  it("names the earlier decision when deciding again", async () => {
    await open(PARTIAL);
    fireEvent.click(screen.getByRole("button", { name: strings.rejectLabel("The app runs") }));
    await waitFor(() => {
      expect(row("The app runs").getByText(strings.actions.reject ?? "")).toBeTruthy();
    });
    fireEvent.click(screen.getByRole("button", { name: strings.approveLabel("The app runs") }));
    await waitFor(() => {
      expect(posts()).toHaveLength(2);
    });
    expect(posts()[1]?.body).toEqual({
      based_on_event_id: "00000000-0000-4000-9000-000000000001",
      draft_set: SET_OF_PARTIAL,
    });
  });

  it("cannot approve a criterion with no draft score", async () => {
    await open(PARTIAL);
    const button = screen.getByRole("button", {
      name: strings.approveLabel("Design choices explained"),
    }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
  });

  it("edits the score and feedback, and the preview follows", async () => {
    await open(PARTIAL);
    fireEvent.click(
      screen.getByRole("button", { name: strings.editLabel("Design choices explained") }),
    );
    fireEvent.change(screen.getByLabelText(strings.editScore(5)), { target: { value: "2" } });
    fireEvent.change(screen.getByLabelText(strings.editFeedback), {
      target: { value: "Name the trade-offs." },
    });
    fireEvent.click(screen.getByRole("button", { name: strings.editSave }));
    await screen.findByText(strings.decisionSaved("Design choices explained"));
    expect(posts()[0]?.body).toEqual({
      based_on_event_id: null,
      draft_set: SET_OF_PARTIAL,
      score: 2,
      feedback: "Name the trade-offs.",
    });
    const preview = screen.getByRole("region", { name: strings.previewTitle });
    await waitFor(() => {
      expect(preview.textContent).toContain(strings.previewTotal(15, 20));
    });
    expect(preview.textContent).toContain("Design choices explained: 2 / 5\nName the trade-offs.");
  });

  it("checks the edit before sending, naming each field's problem", async () => {
    await open(PARTIAL);
    fireEvent.click(screen.getByRole("button", { name: strings.editLabel("The app runs") }));
    const score = screen.getByLabelText(strings.editScore(10));
    fireEvent.change(score, { target: { value: "11" } });
    fireEvent.change(screen.getByLabelText(strings.editFeedback), { target: { value: " " } });
    fireEvent.click(screen.getByRole("button", { name: strings.editSave }));
    expect(screen.getByText(strings.scoreOutOfRange(10))).toBeTruthy();
    expect(screen.getByText(strings.feedbackMissing)).toBeTruthy();
    expect(score.getAttribute("aria-invalid")).toBe("true");
    expect(score.getAttribute("aria-describedby")).not.toBeNull();
    expect(posts()).toHaveLength(0);
  });

  it("keeps the typed text when the service refuses, and says why", async () => {
    await open(PARTIAL);
    fireEvent.click(screen.getByRole("button", { name: strings.editLabel("The app runs") }));
    // Someone else decides meanwhile: the fake now holds a decision this page has not seen.
    await fetch(`../api/courses/6/submissions/${PARTIAL}/criteria/1/reject`, {
      method: "POST",
      headers: { "X-LearnOps-CSRF": FAKE_CSRF },
      body: JSON.stringify({ based_on_event_id: null }),
    });
    fireEvent.change(screen.getByLabelText(strings.editFeedback), {
      target: { value: "My own words." },
    });
    fireEvent.click(screen.getByRole("button", { name: strings.editSave }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Someone else changed");
    expect(alert.textContent).toContain("Reload the submission");
    expect((screen.getByLabelText(strings.editFeedback) as HTMLTextAreaElement).value).toBe(
      "My own words.",
    );
  });

  it("offers Withdraw instead of Approve once approved, and withdrawing brings Approve back", async () => {
    await open(PARTIAL);
    fireEvent.click(screen.getByRole("button", { name: strings.approveLabel("The app runs") }));
    const revoke = await screen.findByRole("button", { name: strings.revokeLabel("The app runs") });
    expect(screen.queryByRole("button", { name: strings.approveLabel("The app runs") })).toBeNull();
    fireEvent.click(revoke);
    await screen.findByRole("button", { name: strings.approveLabel("The app runs") });
    expect(posts()[1]?.path).toBe(`/api/courses/6/submissions/${PARTIAL}/criteria/1/revoke`);
    expect(posts()[1]?.body).toEqual({
      based_on_event_id: "00000000-0000-4000-9000-000000000001",
      draft_set: SET_OF_PARTIAL,
    });
    expect(row("The app runs").getByText(strings.actions.revoke ?? "x")).toBeTruthy();
  });

  it("does not offer Reject again for a rejected criterion", async () => {
    await open(PARTIAL);
    fireEvent.click(screen.getByRole("button", { name: strings.rejectLabel("The app runs") }));
    await screen.findByText(strings.decisionSaved("The app runs"));
    await waitFor(() => {
      expect(
        screen.queryByRole("button", { name: strings.rejectLabel("The app runs") }),
      ).toBeNull();
    });
    expect(screen.getByRole("button", { name: strings.approveLabel("The app runs") })).toBeTruthy();
  });

  it("refuses feedback longer than the service accepts, and sends nothing", async () => {
    await open(PARTIAL);
    fireEvent.click(screen.getByRole("button", { name: strings.editLabel("The app runs") }));
    fireEvent.change(screen.getByLabelText(strings.editFeedback), {
      target: { value: "x".repeat(10001) },
    });
    fireEvent.click(screen.getByRole("button", { name: strings.editSave }));
    expect(screen.getByText(strings.feedbackTooLong(10000))).toBeTruthy();
    expect(posts()).toHaveLength(0);
  });

  it("offers no decisions when the AI could not draft the submission", async () => {
    await open(NO_DRAFT);
    expect(screen.getByText(strings.detailDraftUnavailable)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^Approve|^Edit|^Reject/ })).toBeNull();
  });

  it("offers no decisions once the submission is past review", async () => {
    await open(WRITTEN);
    expect(screen.getByText(strings.pastReview)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Approve/ })).toBeNull();
  });

  it("says so when the session has no CSRF token, and sends nothing", async () => {
    vi.unstubAllGlobals();
    sent = fakeService();
    const real = globalThis.fetch;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        const answer = await real(url, init);
        if (!url.endsWith("/session")) return answer;
        const body = (await answer.json()) as Record<string, unknown>;
        delete body.csrf_token;
        return new Response(JSON.stringify(body), { status: 200 });
      }),
    );
    await open(PARTIAL);
    fireEvent.click(screen.getByRole("button", { name: strings.approveLabel("The app runs") }));
    expect((await screen.findByRole("alert")).textContent).toContain(strings.cannotChange);
    expect(posts()).toHaveLength(0);
  });
  it("moves focus into the form, and back to Edit when it closes", async () => {
    await open(PARTIAL);
    fireEvent.click(screen.getByRole("button", { name: strings.editLabel("The app runs") }));
    expect(document.activeElement).toBe(screen.getByLabelText(strings.editScore(10)));
    fireEvent.click(screen.getByRole("button", { name: strings.editCancel }));
    expect(document.activeElement).toBe(
      screen.getByRole("button", { name: strings.editLabel("The app runs") }),
    );
  });
});

describe("approving all criteria as drafted", () => {
  it("is offered only when every draft is ready and nothing is decided", async () => {
    await open(PARTIAL);
    expect(screen.queryByRole("button", { name: strings.approveAll })).toBeNull();
  });

  it("names the draft set shown and approves every criterion", async () => {
    await open(CLEAN);
    fireEvent.click(screen.getByRole("button", { name: strings.approveAll }));
    await screen.findByText(strings.approveAllDone);
    expect(posts()[0]?.path).toBe(
      `/api/courses/6/submissions/${CLEAN}/approve-all?draft_set=11111111-0000-4000-8000-000000000005`,
    );
    await waitFor(() => {
      expect(screen.getAllByText(/^Approved: /)).toHaveLength(3);
    });
    expect(screen.queryByRole("button", { name: strings.approveAll })).toBeNull();
  });
});

describe("approving unchanged drafts in bulk", () => {
  it("asks first, and cancelling sends nothing", async () => {
    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: strings.bulkStart }));
    expect(screen.getByText(strings.bulkConfirmText)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: strings.bulkCancel }));
    expect(posts()).toHaveLength(0);
    expect(document.activeElement?.textContent).toBe(strings.bulkStart);
  });

  it("approves the clean submissions and says how many are left", async () => {
    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: strings.bulkStart }));
    fireEvent.click(screen.getByRole("button", { name: strings.bulkConfirm }));
    // Of 120 made-up rows, 29 are clean (every 4th from 4); users 9012 and 9016 share an open
    // similarity flag, so 27 are approved. The open flag is checked first, so 9001 (open flag, also
    // undrafted) is counted with them: 3 left for similarity.
    const status = await screen.findByText(/^Approved 27 submissions;/);
    expect(status.textContent).toContain(strings.bulkSimilar(3));
    expect(posts()[0]?.path).toBe("/api/courses/6/approve-unchanged");
    expect(posts()[0]?.headers["x-learnops-csrf"]).toBe(FAKE_CSRF);
    // The list loads again and shows the new state of a clean row (Moodle user 9004).
    await waitFor(() => {
      expect(row("Moodle user 9004").getByText(strings.states.approved ?? "")).toBeTruthy();
    });
  });
});
