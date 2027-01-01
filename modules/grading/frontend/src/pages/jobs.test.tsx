import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { FAKE_CSRF } from "../../dev/fakeApi";
import { App } from "../App";
import { JOBS_HREF, submissionHref } from "../router";
import { strings } from "../strings";
import { fakeService, type SentRequest } from "../testing";

let sent: SentRequest[];

async function open() {
  window.location.hash = JOBS_HREF;
  render(<App />);
  return screen.findByRole("table");
}

function posts() {
  return sent.filter((request) => request.method === "POST");
}

function row(name: string) {
  const header = screen.getAllByRole("rowheader").find((h) => h.textContent?.includes(name));
  const found = header?.closest("tr");
  if (found == null) throw new Error(`no row for ${name}`);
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

describe("the status page", () => {
  it("is in the menu, and lists the course's jobs with attempts and the worker's heartbeat", async () => {
    const table = await open();
    expect(screen.getByRole("link", { name: strings.navJobs }).getAttribute("aria-current")).toBe(
      "page",
    );
    expect(within(table).getAllByRole("row")).toHaveLength(5); // the heading row and 4 jobs
    expect(sent.some((r) => r.path === "/api/courses/6/jobs?limit=50")).toBe(true);
    expect(
      row(strings.jobTypes.fetch ?? "x").getByText(strings.jobStatuses.done ?? "x"),
    ).toBeTruthy();
    const failed = row(strings.jobTypes.draft ?? "x");
    expect(failed.getByText(strings.attemptsOf(1, 5))).toBeTruthy(); // the running draft comes first
    expect(screen.getByText(strings.jobErrorCode("model_unavailable"))).toBeTruthy();
    expect(screen.getByText(strings.attemptsOf(5, 5))).toBeTruthy();
  });

  it("says what each spend reason means and what to do, and shows an unknown code alone", () => {
    for (const code of ["budget_exceeded", "spend_unreconciled", "cost_ceiling_unknown"]) {
      expect(strings.jobErrorCode(code)).toContain(`Reason: ${code}. `);
    }
    expect(strings.jobErrorCode("something_new")).toBe("Reason: something_new");
  });

  it("links a job to its submission", async () => {
    await open();
    const links = screen.getAllByRole("link", { name: strings.openJobSubmission });
    expect(links[0]?.getAttribute("href")).toBe(
      submissionHref("00000000-0000-4000-8000-000000000001"),
    );
  });

  it("offers Cancel only for a waiting job, and cancelling it shows it cancelled", async () => {
    await open();
    const buttons = screen.getAllByRole("button", { name: /^Cancel the / });
    expect(buttons).toHaveLength(1);
    fireEvent.click(buttons[0] as HTMLElement);
    expect((await screen.findByRole("status")).textContent).toBe(strings.cancelled);
    const [post] = posts();
    expect(post?.path).toBe("/api/courses/6/jobs/22222222-0000-4000-8000-000000000002/cancel");
    expect(post?.headers["x-learnops-csrf"]).toBe(FAKE_CSRF);
    await waitFor(() => {
      expect(screen.queryAllByRole("button", { name: /^Cancel the / })).toHaveLength(0);
    });
    expect(
      row(strings.jobTypes.http_check ?? "x").getByText(strings.jobStatuses.cancelled ?? "x"),
    ).toBeTruthy();
  });

  it("offers Cancel for a running check, but not for another running job", async () => {
    const fake = globalThis.fetch;
    const job = (n: number, type: string) => ({
      job: `33333333-0000-4000-8000-00000000000${String(n)}`,
      type,
      status: "running",
      version: null,
      attempts: 1,
      max_attempts: 3,
      run_after: "2026-12-30T09:00:00Z",
      created_at: `2026-12-30T09:0${String(n)}:00Z`,
      started_at: "2026-12-30T09:05:00Z",
      finished_at: null,
      error_code: null,
      worker_last_seen: null,
    });
    vi.stubGlobal("fetch", (url: string, init?: RequestInit) =>
      url.includes("/jobs?")
        ? Promise.resolve(
            new Response(
              JSON.stringify({ jobs: [job(1, "check"), job(2, "draft")], more: false }),
              {
                headers: { "Content-Type": "application/json" },
              },
            ),
          )
        : fake(url, init),
    );
    await open();
    expect(screen.getAllByRole("button", { name: /^Cancel the / })).toHaveLength(1);
  });

  it("queues a fetch once, and says when one is already waiting", async () => {
    await open();
    fireEvent.click(screen.getByRole("button", { name: strings.fetchStart }));
    expect((await screen.findByText(strings.fetchQueued)).getAttribute("role")).toBe("status");
    expect(posts()[0]?.path).toBe("/api/courses/6/fetch");
    await waitFor(() => {
      expect(screen.getAllByRole("row")).toHaveLength(6);
    });
    fireEvent.click(screen.getByRole("button", { name: strings.fetchStart }));
    await screen.findByText(strings.fetchAlready);
    expect(screen.getAllByRole("row")).toHaveLength(6);
  });

  it("shows the service's refusal when a job can no longer be cancelled", async () => {
    await open();
    // The worker takes the job meanwhile: the fake now refuses the cancel.
    await fetch("../api/courses/6/jobs/22222222-0000-4000-8000-000000000002/cancel", {
      method: "POST",
      headers: { "X-LearnOps-CSRF": FAKE_CSRF },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Cancel the / }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("already started or ended");
    expect(alert.textContent).toContain("Refresh its status");
  });

  it("loads the list again on Refresh", async () => {
    await open();
    const before = sent.filter((r) => r.path.startsWith("/api/courses/6/jobs?")).length;
    fireEvent.click(screen.getByRole("button", { name: strings.refresh }));
    await waitFor(() => {
      expect(sent.filter((r) => r.path.startsWith("/api/courses/6/jobs?")).length).toBe(before + 1);
    });
  });
});
