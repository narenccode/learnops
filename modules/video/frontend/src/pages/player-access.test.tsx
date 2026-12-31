import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { forgetToken } from "../api";
import { fill, strings } from "../strings";
import { leaveFullScreen } from "../player/FullScreen";
import { PlayerPage } from "./PlayerPage";

const ID = "0b9f6f0e-3b0a-4c1e-9d7e-2f4b6a1c8d55";
let roles: string[];
let asked: (string | null)[];

beforeEach(() => {
  forgetToken();
  localStorage.clear();
  roles = ["main", "camera", "screen"];
  asked = [];
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  Object.defineProperty(HTMLElement.prototype, "requestFullscreen", {
    configurable: true,
    value: function (this: HTMLElement) {
      asked.push(this.getAttribute("data-role"));
      return Promise.resolve();
    },
  });
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) => {
      const body = String(url).includes("lti/session")
        ? { csrf_token: "tok", launch: { role: "mentor", context: { id: "42" } } }
        : {
            title: "Intro",
            duration_s: 600,
            mode: roles.length > 1 ? "dual" : "single",
            approved: true,
            poster: null,
            tracks: roles.map((role) => ({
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
  Reflect.deleteProperty(HTMLElement.prototype, "requestFullscreen");
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const pane = (role: "screen" | "camera" | "main") =>
  screen.queryByRole("button", {
    name: fill(strings.playerFullScreen, { pane: strings.playerTracks[role] }),
  });
async function open() {
  render(<PlayerPage id={ID} />);
  await screen.findByRole("button", { name: strings.playerPlay });
}

test("each pane that is shown can be put on the full screen", async () => {
  await open();
  fireEvent.click(pane("screen") as HTMLElement);
  fireEvent.click(pane("camera") as HTMLElement);
  expect(asked).toEqual(["screen", "camera"]);
  fireEvent.click(screen.getByRole("button", { name: strings.playerModes.slides }));
  expect(pane("camera")).toBeNull();
  expect(pane("screen")).toBeTruthy();
});

test("a single video has one full-screen button", async () => {
  roles = ["main"];
  await open();
  fireEvent.click(pane("main") as HTMLElement);
  expect(asked).toEqual(["main"]);
});

test("every control has a name a screen reader can say", async () => {
  await open();
  const controls = document.querySelectorAll<HTMLElement>("button, input, select, video");
  const unnamed = [...controls].filter(
    (c) =>
      !c.getAttribute("aria-label") &&
      !c.textContent?.trim() &&
      !c.closest("label")?.textContent?.trim() &&
      !c.querySelector("img[alt]:not([alt=''])"),
  );
  expect(controls.length).toBeGreaterThan(8);
  expect(unnamed.map((c) => c.outerHTML)).toEqual([]);
});

test("nothing moves on its own, so reduced motion has nothing to stop", () => {
  // Any animation added later must be written inside a prefers-reduced-motion query.
  const css = readFileSync("src/styles.css", "utf8");
  expect(css).not.toMatch(/animation|transition|scroll-behavior:\s*smooth|@keyframes/);
});

// iPhones have no standard full screen on a video: entering and leaving both use the WebKit names.
test("the older iPhone full screen is left as well, so a question is not hidden", async () => {
  await open();
  const video = document.querySelector("video") as HTMLVideoElement & {
    webkitDisplayingFullscreen?: boolean;
    webkitEnterFullscreen?: () => void;
    webkitExitFullscreen?: () => void;
  };
  const left = vi.fn();
  Object.defineProperty(video, "requestFullscreen", { value: undefined, configurable: true });
  video.webkitEnterFullscreen = () => (video.webkitDisplayingFullscreen = true);
  video.webkitExitFullscreen = () => {
    video.webkitDisplayingFullscreen = false;
    left();
  };
  leaveFullScreen();
  expect(left).not.toHaveBeenCalled();
  video.webkitEnterFullscreen();
  leaveFullScreen();
  expect(left).toHaveBeenCalledOnce();
  expect(video.webkitDisplayingFullscreen).toBe(false);
});
