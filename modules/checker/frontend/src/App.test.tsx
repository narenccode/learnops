import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { App } from "./App";
import { strings } from "./strings";

const session = { course: { id: "70", title: "Test course" }, csrf_token: "t0ken" };
const item = { section: 4, idnumber: "wk-01-task", title: "Week 1 task" };
const done = {
  id: "r1",
  name: "sample.mbz",
  status: "succeeded",
  created_at: "2026-12-23T10:00:00Z",
  summary: { errors: 1, warnings: 0, not_checked: 1 },
  results: {
    findings: [
      { rule: "CK-03", severity: "error", message: "Points differ.", fix_hint: "Fix it.", item },
    ],
    not_checked: [{ rule: "CK-01", item, reason: "Access unclear." }],
  },
};

function answer(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

function serve(routes: Record<string, () => Response>) {
  const spy = vi.fn(async (url: string, init?: RequestInit) => {
    const route = routes[`${init?.method ?? "GET"} ${url}`];
    return route ? route() : answer({ message: "unknown" }, 404);
  });
  vi.stubGlobal("fetch", spy);
  return spy;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("App", () => {
  it("shows findings with rule, place and fix, and not-checked rules apart", async () => {
    serve({
      "GET ../api/session": () => answer(session),
      "GET ../api/runs": () => answer({ runs: [done] }),
      "GET ../api/runs/r1": () => answer(done),
    });
    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: /sample\.mbz/ }));
    expect(await screen.findByText("Points differ.", { exact: false })).toBeTruthy();
    expect(screen.getByText(/Section 4 · Week 1 task/, { selector: "p" })).toBeTruthy();
    expect(screen.getByText(/Fix it\./)).toBeTruthy();
    expect(screen.getByText(`${strings.notChecked} (1)`)).toBeTruthy();
  });

  it("uploads with the CSRF token and follows the run until it ends", async () => {
    let reads = 0;
    const spy = serve({
      "GET ../api/session": () => answer(session),
      "GET ../api/runs": () => answer({ runs: [] }),
      "POST ../api/runs": () => answer({ id: "r1", status: "queued" }, 202),
      "GET ../api/runs/r1": () =>
        answer(reads++ === 0 ? { ...done, status: "queued", results: null } : done),
    });
    render(<App pollMs={5} />);
    const input = await screen.findByLabelText(strings.fileLabel);
    fireEvent.change(input, { target: { files: [new File(["x"], "sample.mbz")] } });
    fireEvent.submit(input.closest("form") as HTMLFormElement);
    expect(await screen.findByText(strings.succeeded)).toBeTruthy();
    const post = spy.mock.calls.find(([, init]) => init?.method === "POST");
    expect(post?.[1]?.headers).toEqual({ "X-LearnOps-CSRF": "t0ken" });
  });

  it("asks for a file when none is chosen", async () => {
    serve({
      "GET ../api/session": () => answer(session),
      "GET ../api/runs": () => answer({ runs: [] }),
    });
    render(<App />);
    const input = await screen.findByLabelText(strings.fileLabel);
    fireEvent.submit(input.closest("form") as HTMLFormElement);
    expect((await screen.findByRole("alert")).textContent).toBe(strings.chooseFile);
  });

  it("shows the service's message when the session has ended", async () => {
    serve({ "GET ../api/session": () => answer({ message: "Open it again from Moodle." }, 401) });
    render(<App />);
    expect((await screen.findByRole("alert")).textContent).toBe("Open it again from Moodle.");
    expect(screen.queryByLabelText(strings.fileLabel)).toBeNull();
  });
});
