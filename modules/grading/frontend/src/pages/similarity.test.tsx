import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { FAKE_CSRF, fakeRows } from "../../dev/fakeApi";
import { App } from "../App";
import { submissionHref } from "../router";
import { strings } from "../strings";
import { fakeService, type SentRequest } from "../testing";

// The fake's flags: user 9001 has an open report flag with 9003 and a code flag with 9005 already
// looked at; 9012 and 9016 share an open flag. Made-up data only.
const ROWS = fakeRows(120);
const WITH_FLAGS = ROWS[1]?.version ?? "";
const OTHER = ROWS[3]?.version ?? "";
const NO_FLAGS = ROWS[4]?.version ?? "";
const OPEN_FLAG = "22222222-0000-4000-8000-000000000001";

let sent: SentRequest[];

async function open(version: string) {
  window.location.hash = submissionHref(version);
  render(<App />);
  await screen.findByRole("heading", { level: 2 });
}

function section() {
  return within(screen.getByRole("region", { name: strings.similarityTitle }));
}

beforeEach(() => {
  sent = fakeService();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("similarity flags on the list", () => {
  it("counts open flags under Needs attention, and not acknowledged ones", async () => {
    render(<App />);
    const header = await screen.findByRole("rowheader", { name: /Moodle user 9001$/ });
    expect(header.closest("tr")?.textContent).toContain("1 similar to another");
    const clean = screen.getByRole("rowheader", { name: /Moodle user 9012$/ }).closest("tr");
    expect(clean?.textContent).toContain("1 similar to another");
    const none = screen.getByRole("rowheader", { name: /Moodle user 9004$/ }).closest("tr");
    expect(none?.textContent).not.toContain("similar");
  });
});

describe("similarity flags on a submission", () => {
  it("lists each flag with its kind, score and the other submission, and says it is no decision", async () => {
    await open(WITH_FLAGS);
    const flags = section();
    expect(flags.getByText(strings.similarityIntro)).toBeTruthy();
    const items = flags.getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(items[0]?.textContent).toContain(strings.similarityKinds.report);
    expect(items[0]?.textContent).toContain(strings.similarityScore(0.91, 0.8));
    expect(items[1]?.textContent).toContain(strings.similarityKinds.code);
    const link = flags.getByRole("link", { name: strings.similarityOther(9003) });
    expect(link.getAttribute("href")).toBe(submissionHref(OTHER));
    expect(strings.similarityIntro).toContain("not a plagiarism decision");
  });

  it("offers the button only for a flag nobody has looked at", async () => {
    await open(WITH_FLAGS);
    const flags = section();
    expect(flags.getAllByRole("button")).toHaveLength(1);
    expect(
      flags.getByRole("button", { name: strings.similarityAcknowledgeLabel(9003) }),
    ).toBeTruthy();
    expect(flags.getAllByRole("listitem")[1]?.textContent).toMatch(/^Code.*Looked at /s);
  });

  it("acknowledges with the CSRF token, then shows the flag as looked at", async () => {
    await open(WITH_FLAGS);
    fireEvent.click(
      section().getByRole("button", { name: strings.similarityAcknowledgeLabel(9003) }),
    );
    await screen.findByText(strings.similarityDone);
    const post = sent.find((r) => r.method === "POST");
    expect(post?.path).toBe(`/api/courses/6/flags/${OPEN_FLAG}/acknowledge`);
    expect(post?.headers["x-learnops-csrf"]).toBe(FAKE_CSRF);
    await waitFor(() => {
      expect(section().queryAllByRole("button")).toHaveLength(0);
    });
    // Nothing else moved: the criteria still have no decision.
    expect(screen.getAllByText(strings.noDecision).length).toBeGreaterThan(0);
  });

  it("shows the service's message when the flag was already acknowledged", async () => {
    await open(WITH_FLAGS);
    const button = section().getByRole("button", {
      name: strings.similarityAcknowledgeLabel(9003),
    });
    // Someone else acknowledges it first, from another tab.
    await fetch(`../api/courses/6/flags/${OPEN_FLAG}/acknowledge`, {
      method: "POST",
      headers: { "X-LearnOps-CSRF": FAKE_CSRF },
    });
    fireEvent.click(button);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("was already acknowledged");
    expect(alert.textContent).toContain("Reload the submission");
  });

  it("shows no section for a submission without flags", async () => {
    await open(NO_FLAGS);
    expect(screen.queryByRole("region", { name: strings.similarityTitle })).toBeNull();
  });
});
