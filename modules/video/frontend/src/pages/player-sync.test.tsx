import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { forgetToken } from "../api";
import { strings } from "../strings";
import { PlayerPage } from "./PlayerPage";

const ID = "0b9f6f0e-3b0a-4c1e-9d7e-2f4b6a1c8d55";
const track = (role: string) => ({
  role,
  url: `https://media.example.test/${role}.mp4`,
  height: null,
});
const LESSON = {
  title: "Intro",
  duration_s: 120,
  mode: "dual",
  approved: true,
  poster: null,
  tracks: ["main", "camera", "screen"].map(track),
};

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
        : LESSON;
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

function video(role: string): HTMLVideoElement {
  const found = document.querySelector<HTMLVideoElement>(`video[data-role="${role}"]`);
  if (found === null) throw new Error(`no ${role} video`);
  return found;
}
const ready = (role: string, state: number) =>
  Object.defineProperty(video(role), "readyState", { configurable: true, value: state });
const playedOn = () => vi.mocked(HTMLMediaElement.prototype.play).mock.contexts;
const pausedOn = () => vi.mocked(HTMLMediaElement.prototype.pause).mock.contexts;
const tick = () => act(() => vi.advanceTimersByTime(250));

async function playing() {
  render(<PlayerPage id={ID} />);
  const play = await screen.findByRole("button", { name: strings.playerPlay });
  vi.useFakeTimers();
  fireEvent.click(play);
  fireEvent.play(video("screen"));
}

const chooseSpeed = (value: string) =>
  fireEvent.change(screen.getByRole("combobox", { name: strings.playerSpeed }), {
    target: { value },
  });

test("a chosen speed is set on both videos and on one loaded later", async () => {
  await playing();
  chooseSpeed("1.75");
  expect([video("screen").playbackRate, video("camera").playbackRate]).toEqual([1.75, 1.75]);
  video("camera").playbackRate = 1;
  fireEvent.loadedMetadata(video("camera"));
  expect(video("camera").playbackRate).toBe(1.75);
});

test("while playing, a drifting camera is nudged, then moved", async () => {
  await playing();
  video("screen").currentTime = 10;
  video("camera").currentTime = 9.92;
  tick();
  expect(video("camera").playbackRate).toBeCloseTo(1.05);
  expect(video("screen").playbackRate).toBe(1);
  video("camera").currentTime = 8;
  tick();
  expect(video("camera").currentTime).toBe(10);
  expect(video("camera").playbackRate).toBe(1);
});

test("nothing is corrected while paused", async () => {
  await playing();
  fireEvent.click(screen.getByRole("button", { name: strings.playerPause }));
  video("screen").currentTime = 10;
  video("camera").currentTime = 8;
  tick();
  expect(video("camera").currentTime).toBe(8);
});

test("a tab shown again is re-aligned at once", async () => {
  await playing();
  video("screen").currentTime = 30;
  video("camera").currentTime = 20;
  fireEvent(document, new Event("visibilitychange"));
  expect(video("camera").currentTime).toBe(30);
});

test("when one video waits for data both pause, and both go on together", async () => {
  await playing();
  ready("screen", 4);
  ready("camera", 2);
  fireEvent.waiting(video("camera"));
  expect(pausedOn()).toEqual([video("screen"), video("camera")]);
  fireEvent.pause(video("screen")); // our own pause: the viewer still wants to play
  expect(screen.getByRole("button", { name: strings.playerPause })).toBeTruthy();
  expect(screen.getByRole("status").textContent).toBe(strings.playerBuffering);

  const before = playedOn().length;
  fireEvent.canPlay(video("screen"));
  expect(playedOn()).toHaveLength(before); // the camera is not ready yet
  ready("camera", 4);
  fireEvent.canPlay(video("camera"));
  expect(playedOn().slice(before)).toEqual([video("screen"), video("camera")]);
  expect(screen.queryByRole("status")).toBeNull();
});

test("Pause during a wait stays paused", async () => {
  await playing();
  ready("screen", 4);
  ready("camera", 2);
  fireEvent.waiting(video("camera"));
  fireEvent.click(screen.getByRole("button", { name: strings.playerPause }));
  const before = playedOn().length;
  ready("camera", 4);
  fireEvent.canPlay(video("camera"));
  expect(playedOn()).toHaveLength(before);
});

test("a camera that fails during a wait lets the slides go on", async () => {
  await playing();
  fireEvent.waiting(video("camera"));
  const before = playedOn().length;
  fireEvent.error(video("camera"));
  expect(playedOn().slice(before)).toEqual([video("screen")]);
});
