import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { FAKE_CSRF, fakeRows } from "../../dev/fakeApi";
import { postJson } from "../api";
import { App } from "../App";
import { submissionHref } from "../router";
import { strings } from "../strings";
import { fakeService, type SentRequest } from "../testing";

// The fake's last writes: row 9 was refused (locked grade), row 15 is not confirmed, row 10 is not
// confirmed because Moodle already holds the grade, row 22 was written. Made-up data only.
const ROWS = fakeRows(120);
const REFUSED = ROWS[9]?.version ?? "";
const UNKNOWN = ROWS[15]?.version ?? "";
const HELD = ROWS[10]?.version ?? "";
const WRITTEN = ROWS[22]?.version ?? "";
const NEVER = ROWS[3]?.version ?? "";
const ATTEMPT = "33333333-0000-4000-8000-000000000016";

const status = (name: string) => strings.writeStatuses[name] ?? "";

let sent: SentRequest[];

async function open(version: string) {
  window.location.hash = submissionHref(version);
  render(<App />);
  await screen.findByRole("heading", { level: 2 });
}

function panel() {
  return within(screen.getByRole("region", { name: strings.writeTitle }));
}

beforeEach(() => {
  sent = fakeService();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("the last write on a submission", () => {
  it("says what happened and offers the button for a refused write", async () => {
    await open(REFUSED);
    expect(panel().getByText(status("refused"))).toBeTruthy();
    expect(panel().getByText(/refused_locked/)).toBeTruthy();
    expect(panel().getByRole("button", { name: strings.writeRetryStart })).toBeTruthy();
  });

  it("offers it for a write that is not confirmed", async () => {
    await open(UNKNOWN);
    expect(panel().getByText(status("unknown"))).toBeTruthy();
    expect(panel().getByRole("button", { name: strings.writeRetryStart })).toBeTruthy();
  });

  it("does not offer it when Moodle already holds the grade: the mentor confirms it there", async () => {
    await open(HELD);
    expect(panel().getByText(strings.writeConfirmed)).toBeTruthy();
    expect(panel().queryAllByRole("button")).toHaveLength(0);
  });

  it("does not offer it for a written grade, and shows nothing when none was written", async () => {
    await open(WRITTEN);
    expect(panel().getByText(status("written"))).toBeTruthy();
    expect(panel().queryAllByRole("button")).toHaveLength(0);
    cleanup();
    await open(NEVER);
    expect(screen.queryByRole("region", { name: strings.writeTitle })).toBeNull();
  });
});

describe("sending it again", () => {
  it("asks first and sends nothing until the mentor confirms", async () => {
    await open(REFUSED);
    fireEvent.click(panel().getByRole("button", { name: strings.writeRetryStart }));
    expect(panel().getByText(strings.writeRetryText)).toBeTruthy();
    expect(sent.some((r) => r.method === "POST")).toBe(false);
    fireEvent.click(panel().getByRole("button", { name: strings.assignmentCancel }));
    expect(panel().queryByText(strings.writeRetryText)).toBeNull();
    expect(sent.some((r) => r.method === "POST")).toBe(false);
  });

  it("posts with the CSRF token, then shows the retry waiting and no button", async () => {
    await open(UNKNOWN);
    fireEvent.click(panel().getByRole("button", { name: strings.writeRetryStart }));
    fireEvent.click(panel().getByRole("button", { name: strings.writeRetryConfirm }));
    await screen.findByText(strings.writeRetryDone);
    const post = sent.find((r) => r.method === "POST");
    expect(post?.path).toBe(`/api/courses/6/write-attempts/${ATTEMPT}/retry`);
    expect(post?.headers["x-learnops-csrf"]).toBe(FAKE_CSRF);
    await waitFor(() => {
      expect(panel().getByText(strings.writeQueued)).toBeTruthy();
    });
    expect(panel().queryAllByRole("button")).toHaveLength(0);
  });

  it("shows the service's refusal in its own words when another tab already sent it", async () => {
    await open(UNKNOWN);
    // Another tab asked first: the page still shows the button, but the service has queued the retry.
    await postJson(`courses/6/write-attempts/${ATTEMPT}/retry`);
    fireEvent.click(panel().getByRole("button", { name: strings.writeRetryStart }));
    fireEvent.click(panel().getByRole("button", { name: strings.writeRetryConfirm }));
    const message = await screen.findByText(/This write cannot be sent again/);
    expect(message).toBeTruthy();
    expect(screen.queryByText(strings.writeRetryDone)).toBeNull();
    expect(sent.filter((r) => r.method === "POST")).toHaveLength(2);
  });
});
