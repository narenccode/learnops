import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { FAKE_CSRF } from "../../dev/fakeApi";
import { App } from "../App";
import { ASSIGNMENTS_HREF } from "../router";
import { strings } from "../strings";
import { fakeService, type SentRequest } from "../testing";

// The fake's assignments (made-up): 101 confirmed as demo-project, 102 to confirm, 103 a team one.
let sent: SentRequest[];

async function open() {
  window.location.hash = ASSIGNMENTS_HREF;
  render(<App />);
  await screen.findByRole("heading", { name: "Demo report" });
}

function item(name: string) {
  const found = screen.getByRole("heading", { name }).closest("li");
  if (found === null) throw new Error(`no item ${name}`);
  return within(found);
}

function posts() {
  return sent.filter((request) => request.method === "POST");
}

function type(name: string, value: string) {
  fireEvent.change(item(name).getByLabelText(strings.assignmentIdLabel(name)), {
    target: { value },
  });
  fireEvent.click(item(name).getByRole("button", { name: strings.assignmentConfirmStart }));
}

beforeEach(() => {
  sent = fakeService();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("the assignment confirmation page", () => {
  it("is in the menu and lists each assignment with its status, grade and confirmation", async () => {
    await open();
    const link = screen.getByRole("link", { name: strings.navAssignments });
    expect(link.getAttribute("aria-current")).toBe("page");
    expect(item("Demo project").getByText(/Confirmed as demo-project/)).toBeTruthy();
    expect(item("Demo project").queryByRole("textbox")).toBeNull();
    const report = item("Demo report");
    expect(report.getByText(strings.assignmentNotConfirmed)).toBeTruthy();
    expect(report.getByText(/Out of 10/).textContent).toContain(strings.assignmentCriteria(2));
    expect(
      item("Team poster").getByText(new RegExp(strings.assignmentStatuses.team_submission ?? "")),
    ).toBeTruthy();
  });

  it("checks the id's form before asking, and sends nothing for a bad one", async () => {
    await open();
    type("Demo report", "Demo Report!");
    expect(item("Demo report").getByText(strings.assignmentIdBad)).toBeTruthy();
    expect(item("Demo report").queryByRole("group")).toBeNull();
    expect(posts()).toHaveLength(0);
  });

  it("asks first, and cancelling sends nothing", async () => {
    await open();
    type("Demo report", "demo-report");
    const ask = item("Demo report").getByRole("group");
    expect(ask.textContent).toBe(
      strings.assignmentConfirmText("Demo report", "demo-report") +
        strings.assignmentConfirm +
        strings.assignmentCancel,
    );
    fireEvent.click(within(ask).getByRole("button", { name: strings.assignmentCancel }));
    expect(item("Demo report").queryByRole("group")).toBeNull();
    expect(posts()).toHaveLength(0);
  });

  it("confirms with the CSRF token, then shows the assignment as confirmed", async () => {
    await open();
    type("Demo report", "demo-report");
    fireEvent.click(item("Demo report").getByRole("button", { name: strings.assignmentConfirm }));
    await screen.findByText(strings.assignmentDone("Demo report", "demo-report"));
    expect(posts()[0]?.path).toBe("/api/courses/6/assignments/102/confirm");
    expect(posts()[0]?.headers["x-learnops-csrf"]).toBe(FAKE_CSRF);
    expect(posts()[0]?.body).toEqual({ b1_idnumber: "demo-report" });
    await waitFor(() => {
      expect(item("Demo report").getByText(/Confirmed as demo-report/)).toBeTruthy();
    });
  });

  it("shows the service's message when the id is already used by another assignment", async () => {
    await open();
    type("Demo report", "demo-project");
    fireEvent.click(item("Demo report").getByRole("button", { name: strings.assignmentConfirm }));
    const alert = await item("Demo report").findByRole("alert");
    expect(alert.textContent).toContain("already confirmed for another assignment");
    expect(alert.textContent).toContain("ask an administrator");
  });
});
