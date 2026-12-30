import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { forgetToken } from "../api";
import { strings } from "../strings";
import { openPlacement, Placement } from "./Placement";

const A = "11111111-1111-1111-1111-111111111111";
const B = "22222222-2222-2222-2222-222222222222";
const lesson = (id: string, title: string, state = "ready") => ({ id, title, state });
let placement: { body: unknown; status: number };
let sent: unknown[];

beforeEach(() => {
  forgetToken();
  window.location.hash = "";
  placement = { body: { lesson: null, can_set: true }, status: 200 };
  sent = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) => {
      const json = (b: unknown, status = 200) =>
        Promise.resolve(new Response(JSON.stringify(b), { status }));
      if (String(url).includes("lti/session"))
        return json({ csrf_token: "tok", launch: { role: "mentor" } });
      if (init?.method === "PUT") {
        sent.push(JSON.parse(String(init.body)));
        return json({ lesson: B, can_set: true });
      }
      if (String(url).endsWith("placement")) return json(placement.body, placement.status);
      return json({
        lessons: [lesson(A, "Loops"), lesson(B, "Lists"), lesson("c", "New", "queued")],
      });
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("a mentor chooses one of the ready lessons", async () => {
  render(<Placement />);
  const menu = await screen.findByRole("combobox", { name: strings.placementChoose });
  await screen.findByRole("option", { name: "Lists" });
  expect(screen.queryByRole("option", { name: "New" })).toBeNull();
  fireEvent.change(menu, { target: { value: B } });
  fireEvent.click(screen.getByRole("button", { name: strings.placementSave }));
  const link = await screen.findByRole("link", { name: strings.placementOpen });
  expect(link.getAttribute("href")).toBe(`#/play/${B}`);
  expect(sent).toEqual([{ lesson: B }]);
});

test("someone who cannot choose sees only the link", async () => {
  placement.body = { lesson: A, can_set: false };
  render(<Placement />);
  await screen.findByRole("link", { name: strings.placementOpen });
  expect(screen.queryByRole("combobox")).toBeNull();
});

test("nothing is shown when the player is off", async () => {
  placement = { body: { detail: "Not Found" }, status: 404 };
  render(<Placement />);
  await waitFor(() => expect(vi.mocked(fetch)).toHaveBeenCalled());
  expect(screen.queryByRole("combobox")).toBeNull();
});

test("a launch on the first page opens the chosen lesson, and only there", async () => {
  placement.body = { lesson: A, can_set: true };
  await openPlacement();
  expect(window.location.hash).toBe(`#/play/${A}`);
  window.location.hash = "#/upload";
  await openPlacement();
  expect(window.location.hash).toBe("#/upload");
});
