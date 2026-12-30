import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { forgetToken } from "../api";
import { strings } from "../strings";
import { PlayerPage } from "./PlayerPage";

const ID = "0b9f6f0e-3b0a-4c1e-9d7e-2f4b6a1c8d55";
let version: number;
let refused: boolean;
const lesson = () => ({
  title: "Intro",
  duration_s: 600,
  mode: "dual",
  approved: true,
  poster: null,
  tracks: ["main", "camera", "screen"].map((role) => ({
    role,
    url: `https://media.example.test/${role}.mp4?v=${version}`,
    height: null,
  })),
  captions: [{ lang: "en", url: `https://media.example.test/captions.vtt?v=${version}` }],
  urls_expire_at: new Date(Date.now() + 600_000).toISOString(),
});

beforeEach(() => {
  forgetToken();
  localStorage.clear();
  version = 1;
  refused = false;
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) => {
      const body = String(url).includes("lti/session")
        ? { csrf_token: "tok", launch: { role: "mentor", context: { id: "42" } } }
        : lesson();
      const status = refused && !String(url).includes("lti/session") ? 503 : 200;
      return Promise.resolve(new Response(JSON.stringify(body), { status }));
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const sources = (selector: string) =>
  [...document.querySelectorAll(selector)].map((v) => v.getAttribute("src")?.split("/").pop());
const next = (role: string) => {
  const found = document.querySelector<HTMLVideoElement>(`video[data-next][data-role="${role}"]`);
  if (found === null) throw new Error(`no next ${role}`);
  return found;
};

test("new addresses are loaded aside and swapped in at the same moment, still playing", async () => {
  render(<PlayerPage id={ID} />);
  fireEvent.click(await screen.findByRole("button", { name: strings.playerPlay }));
  const [first] = document.querySelectorAll("video");
  if (first === undefined) throw new Error("no video");
  version = 2;
  await act(() => vi.advanceTimersByTimeAsync(541_000));
  expect(sources("video:not([data-next])")).toEqual(["screen.mp4?v=1", "camera.mp4?v=1"]);
  expect(sources("video[data-next]")).toEqual(["screen.mp4?v=2", "camera.mp4?v=2"]);

  first.currentTime = 123;
  fireEvent.change(screen.getByRole("combobox", { name: strings.playerCaptions }), {
    target: { value: "en" },
  });
  const captions = [{ language: "en", mode: "disabled" }];
  Object.defineProperty(next("screen"), "textTracks", { value: captions });
  expect(next("screen").getAttribute("crossorigin")).toBe("anonymous");
  const preloaded = [next("screen"), next("camera")];
  const played = vi.mocked(HTMLMediaElement.prototype.play).mock.contexts.length;
  fireEvent.canPlay(next("screen"));
  fireEvent.canPlay(next("camera"));
  const now = [...document.querySelectorAll("video")];
  expect(sources("video")).toEqual(["screen.mp4?v=2", "camera.mp4?v=2"]);
  // The loaded elements themselves take over; nothing loads a second time.
  expect(now[0]).toBe(preloaded[0]);
  expect(now[1]).toBe(preloaded[1]);
  expect(now.map((v) => v.currentTime)).toEqual([123, 123]);
  expect(vi.mocked(HTMLMediaElement.prototype.play).mock.contexts.slice(played)).toEqual(now);
  expect(now.map((v) => v.muted)).toEqual([false, true]);
  expect(captions[0]?.mode).toBe("showing");
});

test("a failed new address leaves the old video playing", async () => {
  render(<PlayerPage id={ID} />);
  await screen.findByRole("button", { name: strings.playerPlay });
  version = 2;
  await act(() => vi.advanceTimersByTimeAsync(541_000));
  fireEvent.error(next("screen"));
  expect(sources("video")).toEqual(["screen.mp4?v=1", "camera.mp4?v=1"]);
  expect(screen.queryByRole("alert")).toBeNull();
});

test("when renewal fails past expiry the page says what to do and keeps the place", async () => {
  render(<PlayerPage id={ID} />);
  await screen.findByRole("button", { name: strings.playerPlay });
  const [first, second] = document.querySelectorAll("video");
  if (first === undefined) throw new Error("no video");
  first.currentTime = 250;
  fireEvent.timeUpdate(first);
  refused = true;
  await act(() => vi.advanceTimersByTimeAsync(570_000));
  // Failing, but the addresses still work.
  expect(screen.queryByText(strings.playerExpired)).toBeNull();
  await act(() => vi.advanceTimersByTimeAsync(40_000));
  expect(screen.getByRole("alert").textContent).toBe(strings.playerExpired);
  // The expired addresses now fail to load: the videos and the position stay as they were.
  fireEvent.error(first);
  if (second) fireEvent.error(second);
  expect([...document.querySelectorAll("video")]).toEqual([first, second]);
  expect(first.currentTime).toBe(250);
  expect(screen.queryByText(strings.playerNoSlides)).toBeNull();

  // It keeps asking, and recovers at the same place when the server answers again.
  refused = false;
  version = 2;
  await act(() => vi.advanceTimersByTimeAsync(16_000));
  fireEvent.canPlay(next("screen"));
  fireEvent.canPlay(next("camera"));
  expect(screen.queryByText(strings.playerExpired)).toBeNull();
  expect([...document.querySelectorAll("video")].map((v) => v.currentTime)).toEqual([250, 250]);
});
