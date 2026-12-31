import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { forgetToken } from "../api";
import { strings } from "../strings";
import { PlayerPage } from "./PlayerPage";

const ID = "0b9f6f0e-3b0a-4c1e-9d7e-2f4b6a1c8d55";

beforeEach(() => {
  forgetToken();
  localStorage.clear();
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) => {
      const body = String(url).includes("lti/session")
        ? { csrf_token: "tok", launch: { role: "mentor", context: { id: "42" } } }
        : {
            title: "Intro",
            duration_s: 600,
            mode: "dual",
            approved: true,
            poster: null,
            tracks: ["main", "camera", "screen"].map((role) => ({
              role,
              url: `https://media.example.test/${role}.mp4`,
              height: null,
            })),
            slides: [{ t: 0, url: "/1.jpg", text: "" }],
            chapters: [{ start: 0, end: 600, title: "All" }],
          };
      return Promise.resolve(new Response(JSON.stringify(body)));
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const divider = () => screen.queryByRole("separator", { name: strings.playerDivider });
const stage = () => document.querySelector<HTMLElement>(".player-stage");
const split = () => stage()?.parentElement?.style.getPropertyValue("--player-split");
const press = (key: string) => fireEvent.keyDown(divider() as HTMLElement, { key });
async function open() {
  render(<PlayerPage id={ID} />);
  await screen.findByRole("button", { name: strings.playerPlay });
}

test("the divider moves with the arrow keys and stays within limits", async () => {
  await open();
  expect(divider()?.getAttribute("aria-valuenow")).toBe("75");
  press("ArrowLeft");
  expect(split()).toBe("70%");
  press("Home");
  press("ArrowLeft");
  expect(split()).toBe("25%");
  press("End");
  press("ArrowRight");
  expect(split()).toBe("85%");
  expect(divider()?.getAttribute("tabindex")).toBe("0");
});

test("the divider can be dragged", async () => {
  await open();
  const box = stage() as HTMLElement;
  box.getBoundingClientRect = () => ({ left: 100, width: 1000 }) as DOMRect;
  const handle = divider() as HTMLElement;
  handle.setPointerCapture = () => {};
  fireEvent.pointerMove(handle, { clientX: 500 });
  expect(split()).toBe("");
  fireEvent.pointerDown(handle, { clientX: 850, pointerId: 1 });
  fireEvent.pointerMove(handle, { clientX: 500 });
  expect(split()).toBe("40%");
  fireEvent.pointerUp(handle);
  fireEvent.pointerMove(handle, { clientX: 900 });
  expect(split()).toBe("40%");
});

test("only the two-pane layouts have a divider", async () => {
  await open();
  for (const mode of ["pip", "camera", "slides"] as const) {
    fireEvent.click(screen.getByRole("button", { name: strings.playerModes[mode] }));
    expect(divider()).toBeNull();
  }
  fireEvent.click(screen.getByRole("button", { name: strings.playerModes.side }));
  expect(divider()?.getAttribute("aria-valuenow")).toBe("50");
});

test("chapters are in a side panel and the thumbnail strip can be closed", async () => {
  await open();
  const side = screen.getByRole("complementary", { name: strings.playerSide });
  expect(side.textContent).toContain("All");
  const toggle = screen.getByRole("button", { name: strings.playerHideSlides });
  expect(toggle.getAttribute("aria-expanded")).toBe("true");
  fireEvent.click(toggle);
  expect(screen.queryByRole("list", { name: strings.playerSlides })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: strings.playerShowSlides }));
  expect(screen.getByRole("list", { name: strings.playerSlides })).toBeTruthy();
});
