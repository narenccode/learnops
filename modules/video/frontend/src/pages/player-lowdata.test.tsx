import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { forgetToken } from "../api";
import { strings } from "../strings";
import { PlayerPage } from "./PlayerPage";

const ID = "0b9f6f0e-3b0a-4c1e-9d7e-2f4b6a1c8d55";
let roles: string[];

beforeEach(() => {
  forgetToken();
  localStorage.clear();
  roles = ["main", "main-low", "camera", "screen"];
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
            tracks: roles.map((role) => ({
              role,
              url: `https://media.example.test/${role}.mp4`,
              height: null,
            })),
          };
      return Promise.resolve(new Response(JSON.stringify(body)));
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const videos = () => [...document.querySelectorAll("video")];
const shown = () => videos().map((v) => v.getAttribute("data-role"));
const toggle = () => screen.getByRole("button", { name: strings.playerLowData });
const offer = () => screen.queryByRole("button", { name: strings.playerLowSwitch });
async function open() {
  render(<PlayerPage id={ID} />);
  await screen.findByRole("button", { name: strings.playerPlay });
}
function video(): HTMLVideoElement {
  const [first] = videos();
  if (first === undefined) throw new Error("no video");
  return first;
}
function play(at: number) {
  fireEvent.click(screen.getByRole("button", { name: strings.playerPlay }));
  fireEvent.play(video());
  video().currentTime = at;
  fireEvent.timeUpdate(video());
}
function stall() {
  Object.defineProperty(video(), "readyState", { configurable: true, value: 2 });
  fireEvent.waiting(video());
  Object.defineProperty(video(), "readyState", { configurable: true, value: 4 });
  videos().forEach((v) => Object.defineProperty(v, "readyState", { configurable: true, value: 4 }));
  fireEvent.canPlay(video());
}

test("low data plays the 360p copy alone, at the same place, and goes back", async () => {
  await open();
  play(30);
  const played = vi.mocked(HTMLMediaElement.prototype.play).mock.contexts.length;
  fireEvent.click(toggle());
  expect(toggle().getAttribute("aria-pressed")).toBe("true");
  expect(shown()).toEqual(["main-low"]);
  fireEvent.loadedMetadata(video());
  expect(video().currentTime).toBe(30);
  expect(vi.mocked(HTMLMediaElement.prototype.play).mock.contexts.slice(played)).toEqual([video()]);
  fireEvent.click(toggle());
  expect(shown()).toEqual(["screen", "camera"]);
});

test("without a 360p copy only the camera is turned off, and the page says so", async () => {
  roles = ["main", "camera", "screen"];
  await open();
  fireEvent.click(toggle());
  expect(shown()).toEqual(["screen"]);
  expect(screen.getByText(strings.playerNoLowCopy)).toBeTruthy();
});

test("two stalls within a minute offer it, and the viewer chooses", async () => {
  await open();
  const clock = vi.spyOn(Date, "now").mockReturnValue(1_000_000);
  play(10);
  stall();
  expect(offer()).toBeNull();
  clock.mockReturnValue(1_059_000);
  stall();
  expect(shown()).toEqual(["screen", "camera"]);
  fireEvent.click(offer() as HTMLElement);
  expect(shown()).toEqual(["main-low"]);
  expect(offer()).toBeNull();
});

test("stalls more than a minute apart, or from seeking, offer nothing", async () => {
  await open();
  const clock = vi.spyOn(Date, "now").mockReturnValue(1_000_000);
  play(10);
  stall();
  clock.mockReturnValue(1_061_000);
  stall();
  expect(offer()).toBeNull();
  Object.defineProperty(video(), "seeking", { configurable: true, value: true });
  stall();
  stall();
  expect(offer()).toBeNull();
});

test("a single-track lesson without a 360p copy says reduced quality is not available", async () => {
  roles = ["main"];
  await open();
  fireEvent.click(toggle());
  expect(shown()).toEqual(["main"]);
  expect(screen.getByText(strings.playerNoLowQuality)).toBeTruthy();
  expect(screen.queryByText(strings.playerNoLowCopy)).toBeNull();
});
