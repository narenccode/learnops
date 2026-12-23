import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { FAKE_CSRF, fakeRows } from "../../dev/fakeApi";
import { App } from "../App";
import { strings } from "../strings";
import { fakeService, type SentRequest } from "../testing";

// Made-up data only. Of the fake course's 120 rows, the ones in state "approved" are the ones a write queues.
const ROWS = fakeRows(120);
const APPROVED = ROWS.filter((row) => row.state === "approved").length;

let sent: SentRequest[];

function posts() {
  return sent.filter((request) => request.method === "POST");
}

/** Answer the write route with `status` and `body`; every other request goes to the fake service. */
function answerWrite(status: number, body: unknown) {
  const fake = globalThis.fetch;
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === "POST" && url.endsWith("/write")) {
        return Promise.resolve(
          new Response(JSON.stringify(body), {
            status,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      return fake(url, init);
    }),
  );
}

async function ask() {
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: strings.writeBulkStart }));
}

/** The write control's own region: the page has a second status line, for the bulk approval. */
function writing() {
  return within(screen.getByRole("region", { name: strings.writeBulkTitle }));
}

function confirm() {
  fireEvent.click(screen.getByRole("button", { name: strings.writeBulkConfirm }));
}

beforeEach(() => {
  sent = fakeService();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("writing the approved grades to Moodle", () => {
  it("says what it sends and that nothing is released, before it asks", async () => {
    render(<App />);
    await screen.findByRole("button", { name: strings.writeBulkStart });
    expect(screen.getByText(strings.writeBulkIntro)).toBeTruthy();
    expect(strings.writeBulkIntro).toContain("ready for release");
    expect(strings.writeBulkIntro).toContain("learners see nothing");
  });

  it("asks first, and cancelling sends nothing", async () => {
    await ask();
    expect(screen.getByText(strings.writeBulkConfirmText)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: strings.writeBulkCancel }));
    expect(posts()).toHaveLength(0);
    expect(document.activeElement?.textContent).toBe(strings.writeBulkStart);
  });

  it("queues the approved submissions with the CSRF token and says how many", async () => {
    await ask();
    confirm();
    expect(APPROVED).toBeGreaterThan(0);
    const status = await screen.findByText(new RegExp(`^Queued ${String(APPROVED)} grade`));
    expect(status.textContent).toContain(strings.writeBulkNext);
    expect(posts()).toHaveLength(1);
    expect(posts()[0]?.path).toBe("/api/courses/6/write");
    expect(posts()[0]?.headers["x-learnops-csrf"]).toBe(FAKE_CSRF);
    // A write needs no body: the course is the whole request.
    expect(posts()[0]?.body).toBeUndefined();
  });

  it("loads the list again and shows the queued state on a row that was approved", async () => {
    await ask();
    const queued = ROWS.findIndex((row) => row.state === "approved");
    const learner = `Moodle user ${String(ROWS[queued]?.learner)}`;
    confirm();
    await screen.findByText(new RegExp(`^Queued ${String(APPROVED)} grade`));
    await waitFor(() => {
      const header = screen.getByRole("rowheader", { name: new RegExp(learner) });
      const found = header.closest("tr");
      expect(found).not.toBeNull();
      expect(
        within(found as HTMLElement).getByText(strings.states.write_queued ?? ""),
      ).toBeTruthy();
    });
  });

  it("says plainly when nothing was ready, and what is still waiting for review", async () => {
    answerWrite(202, { run: "r", queued: 0, jobs: [], waiting: 4, already_queued: 0, refused: {} });
    await ask();
    confirm();
    await waitFor(() => {
      expect(writing().getByRole("status").textContent).toBe(strings.writeBulkNone(4));
    });
  });

  it("counts a submission that was already written and does not call it queued", async () => {
    answerWrite(202, {
      run: "r",
      queued: 1,
      jobs: ["j"],
      waiting: 0,
      already_queued: 2,
      refused: {},
    });
    await ask();
    confirm();
    await waitFor(() => {
      expect(writing().getByRole("status").textContent).toContain(strings.writeBulkDone(1, 0, 2));
    });
  });

  it("names each refusal by its reason and how many", async () => {
    answerWrite(202, {
      run: "r",
      queued: 0,
      jobs: [],
      waiting: 0,
      already_queued: 0,
      refused: { grade_scale_mismatch: 2, score_out_of_range: 1 },
    });
    await ask();
    confirm();
    await waitFor(() => {
      expect(writing().getByRole("status").textContent).toContain(
        strings.writeBulkRefusals({ grade_scale_mismatch: 2, score_out_of_range: 1 }),
      );
    });
    const said = writing().getByRole("status").textContent;
    expect(said).toContain("2 grade_scale_mismatch");
    expect(said).toContain("1 score_out_of_range");
  });

  it("shows the service's refusal with its hint and does not say anything was queued", async () => {
    answerWrite(503, {
      code: "database_unavailable",
      message: "The grading database did not answer.",
      hint: "Nothing was queued. Try again in a minute.",
    });
    await ask();
    confirm();
    expect(await screen.findByText("The grading database did not answer.")).toBeTruthy();
    expect(screen.getByText("Nothing was queued. Try again in a minute.")).toBeTruthy();
    expect(writing().getByRole("status").textContent).toBe("");
  });

  it("puts focus back on the button that opened it after a successful write", async () => {
    await ask();
    confirm();
    await screen.findByText(new RegExp(`^Queued ${String(APPROVED)} grade`));
    expect(document.activeElement?.textContent).toBe(strings.writeBulkStart);
  });

  it("keeps focus on the form, not lost, after a refusal", async () => {
    answerWrite(503, { code: "database_unavailable", message: "Down.", hint: "Try again." });
    await ask();
    confirm();
    await screen.findByText("Down.");
    expect(document.activeElement).not.toBe(document.body);
    expect(document.activeElement?.textContent).not.toBe("");
  });

  it("can be asked again after a refusal", async () => {
    answerWrite(503, { code: "database_unavailable", message: "Down.", hint: "Try again." });
    await ask();
    confirm();
    await screen.findByText("Down.");
    const again = screen.getByRole("button", { name: strings.writeBulkConfirm });
    expect((again as HTMLButtonElement).disabled).toBe(false);
  });
});
