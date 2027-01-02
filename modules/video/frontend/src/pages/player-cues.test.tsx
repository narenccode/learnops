import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { forgetToken } from "../api";
import { strings } from "../strings";
import { PlayerPage } from "./PlayerPage";

const ID = "0b9f6f0e-3b0a-4c1e-9d7e-2f4b6a1c8d55";
let cues: unknown[];
let activity: unknown;
let answered: string[];

beforeEach(() => {
  forgetToken();
  localStorage.clear();
  answered = [];
  cues = [{ t: 10, type: "h5p", ref: "check-01", label: "Check", required: true }];
  activity = {
    kind: "quiz",
    questions: [
      {
        question: "What repeats?",
        correct_answer: "A loop",
        distractors: ["A name"],
        explanation: "Loops repeat.",
      },
    ],
  };
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) => {
      const body = String(url).includes("lti/session")
        ? { csrf_token: "tok", launch: { role: "mentor", context: { id: "42" } } }
        : String(url).endsWith("/answers")
          ? { answered }
          : String(url).includes("/activities/")
            ? activity
            : {
                title: "Intro",
                duration_s: 600,
                mode: "single",
                approved: true,
                poster: null,
                tracks: [{ role: "main", url: "https://media.example.test/a.mp4", height: null }],
                cues,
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

function video(): HTMLVideoElement {
  const found = document.querySelector("video");
  if (found === null) throw new Error("no video");
  return found;
}
const button = (name: string) => screen.getByRole<HTMLButtonElement>("button", { name });
const pane = () => screen.queryByRole("region", { name: "Check" });
function at(seconds: number) {
  video().currentTime = seconds;
  fireEvent.timeUpdate(video());
}
async function playing() {
  render(<PlayerPage id={ID} />);
  await screen.findByRole("button", { name: strings.playerPlay });
  fireEvent.click(button(strings.playerPlay));
  fireEvent.play(video());
  at(9.8);
}

test("playback pauses at a cue, and a required quiz must be answered to go on", async () => {
  await playing();
  expect(pane()).toBeNull();
  const pauses = vi.mocked(HTMLMediaElement.prototype.pause).mock.calls.length;
  at(10.05);
  expect(vi.mocked(HTMLMediaElement.prototype.pause).mock.calls.length).toBeGreaterThan(pauses);
  fireEvent.pause(video());
  expect(await screen.findByText("What repeats?")).toBeTruthy();
  expect(button(strings.playerContinue).disabled).toBe(true);
  expect(button(strings.playerPlay).disabled).toBe(true);
  fireEvent.click(screen.getByRole("radio", { name: "A name" }));
  expect(screen.getByRole("status").textContent).toContain("A loop");
  expect(screen.getByText("Loops repeat.")).toBeTruthy();
  const plays = vi.mocked(HTMLMediaElement.prototype.play).mock.calls.length;
  fireEvent.click(button(strings.playerContinue));
  expect(pane()).toBeNull();
  expect(vi.mocked(HTMLMediaElement.prototype.play).mock.calls.length).toBe(plays + 1);
});

test("an optional cue can be skipped, and seeking past a cue does not open it", async () => {
  cues = [{ t: 10, type: "h5p", ref: "check-01", label: "Check", required: false }];
  await playing();
  at(10.05);
  fireEvent.click(await screen.findByRole("button", { name: strings.playerSkip }));
  expect(pane()).toBeNull();
  fireEvent.change(screen.getByRole("slider", { name: strings.playerSeek }), {
    target: { value: "5" },
  });
  fireEvent.change(screen.getByRole("slider", { name: strings.playerSeek }), {
    target: { value: "200" },
  });
  at(200.2);
  expect(pane()).toBeNull();
});

test("another activity links to Moodle, a picture is shown, an unknown type is ignored", async () => {
  activity = { kind: "moodle", url: "https://moodle.example.test/course/view.php?id=42" };
  cues = [
    { t: 10, type: "h5p", ref: "x", label: "Check", required: false },
    { t: 20, type: "image", ref: "b.png", label: "Board", required: false, url: "/b.png" },
    { t: 30, type: "hologram", ref: "z", label: "Later", required: true },
  ];
  await playing();
  at(10.05);
  const link = await screen.findByRole("link", { name: strings.playerOpenMoodle });
  expect(link.getAttribute("target")).toBe("_blank");
  fireEvent.click(button(strings.playerSkip));
  at(19.9);
  at(20.1);
  at(20.2);
  expect((await screen.findByRole("img", { name: "Board" })).getAttribute("src")).toBe("/b.png");
  fireEvent.click(button(strings.playerContinue));
  at(29.9);
  at(30.1);
  expect(screen.queryByRole("region", { name: "Later" })).toBeNull();
});

test("a page from a host that is not allowed is not framed", async () => {
  cues = [{ t: 10, type: "url", ref: "https://x.example/1", label: "Check", required: false }];
  await playing();
  at(10.05);
  expect(await screen.findByText(strings.playerNoActivity)).toBeTruthy();
  expect(document.querySelector("iframe")).toBeNull();
});

const h5p = (t: number, label: string, required = false) => ({
  t,
  type: "h5p",
  ref: "check-01",
  label,
  required,
});
const seekTo = (value: string) =>
  fireEvent.change(screen.getByRole("slider", { name: strings.playerSeek }), {
    target: { value },
  });
const region = (name: string) => screen.queryByRole("region", { name });
/** Skips the open cue. Its questions have loaded by then or not; it is optional either way. */
const skip = () => fireEvent.click(screen.getByRole("button", { name: strings.playerSkip }));

test("cues at the same moment open one after the other", async () => {
  cues = [h5p(10, "First"), h5p(10, "Second")];
  await playing();
  at(10.05);
  expect(region("First")).toBeTruthy();
  const plays = vi.mocked(HTMLMediaElement.prototype.play).mock.calls.length;
  skip();
  expect(region("Second")).toBeTruthy();
  expect(vi.mocked(HTMLMediaElement.prototype.play).mock.calls.length).toBe(plays);
  skip();
  expect(region("Second")).toBeNull();
  expect(vi.mocked(HTMLMediaElement.prototype.play).mock.calls.length).toBe(plays + 1);
});

test("a cue at zero opens at the start, also when the first update is late", async () => {
  cues = [h5p(0, "Before you begin")];
  render(<PlayerPage id={ID} />);
  await screen.findByRole("button", { name: strings.playerPlay });
  fireEvent.click(button(strings.playerPlay));
  fireEvent.play(video());
  at(1.4);
  expect(region("Before you begin")).toBeTruthy();
});

test("a late time update does not lose a cue, and goes back to its moment", async () => {
  cues = [h5p(20, "Later one"), h5p(30, "After that")];
  await playing();
  at(45);
  expect(region("Later one")).toBeTruthy();
  // Nothing of the lesson is skipped: playback goes on from the cue.
  expect(video().currentTime).toBe(20);
  skip();
  at(30.2);
  expect(region("After that")).toBeTruthy();
  expect(video().currentTime).toBe(30);
});

test("seeking cannot get past a required cue, until it is done", async () => {
  cues = [h5p(10, "Optional"), h5p(50, "Must", true)];
  await playing();
  seekTo("200");
  expect(region("Must")).toBeTruthy();
  expect(region("Optional")).toBeNull();
  expect(video().currentTime).toBe(50);
  expect(button(strings.playerPlay).disabled).toBe(true);
  // Going back to watch again is allowed.
  seekTo("30");
  expect(region("Must")).toBeNull();
  expect(video().currentTime).toBe(30);
  seekTo("200");
  fireEvent.click(await screen.findByRole("radio", { name: "A name" }));
  fireEvent.click(button(strings.playerContinue));
  seekTo("300");
  expect(region("Must")).toBeNull();
  expect(video().currentTime).toBe(300);
});

test("seeking exactly onto a required cue while playing pauses", async () => {
  cues = [h5p(50, "Must", true)];
  await playing();
  const pauses = vi.mocked(HTMLMediaElement.prototype.pause).mock.calls.length;
  seekTo("50");
  expect(region("Must")).toBeTruthy();
  expect(vi.mocked(HTMLMediaElement.prototype.pause).mock.calls.length).toBeGreaterThan(pauses);
  expect(button(strings.playerPlay).disabled).toBe(true);
});

test("a required quiz that fails to load stays shut and can be tried again", async () => {
  const good = activity;
  activity = undefined;
  const answer = vi.mocked(fetch).getMockImplementation();
  let fail = true;
  vi.mocked(fetch).mockImplementation((url, init) =>
    fail && String(url).includes("/activities/")
      ? Promise.resolve(new Response("{}", { status: 503 }))
      : (answer as typeof fetch)(url, init),
  );
  await playing();
  at(10.05);
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(button(strings.playerContinue).disabled).toBe(true);
  expect(button(strings.playerPlay).disabled).toBe(true);

  activity = good;
  fail = false;
  fireEvent.click(button(strings.playerRetry));
  fireEvent.click(await screen.findByRole("radio", { name: "A name" }));
  expect(screen.queryByRole("alert")).toBeNull();
  expect(button(strings.playerContinue).disabled).toBe(false);
});

const posted = () =>
  vi
    .mocked(fetch)
    .mock.calls.filter(([, init]) => init?.method === "POST")
    .map(([url, init]) => [String(url), JSON.parse(String(init?.body)) as unknown]);

test("the answers are recorded when the quiz is finished, not when it is skipped", async () => {
  cues = [h5p(10, "Check"), h5p(20, "Again")];
  await playing();
  at(10.05);
  skip();
  at(20.05);
  fireEvent.click(await screen.findByRole("radio", { name: "A name" }));
  fireEvent.click(button(strings.playerContinue));
  await vi.waitFor(() => expect(posted()).toHaveLength(1));
  expect(posted()[0]).toEqual([`../lessons/${ID}/activities/check-01`, { answers: ["A name"] }]);
});

test("a quiz finished before can be passed, and skipped when it comes up", async () => {
  answered = ["check-01"];
  await playing();
  await vi.waitFor(() =>
    expect(vi.mocked(fetch)).toHaveBeenCalledWith(
      expect.stringContaining("/answers"),
      expect.anything(),
    ),
  );
  await new Promise((resolve) => setTimeout(resolve, 0));
  seekTo("200");
  expect(region("Check")).toBeNull();
  expect(video().currentTime).toBe(200);
  seekTo("5");
  at(10.05);
  expect(region("Check")).toBeTruthy();
  expect(button(strings.playerPlay).disabled).toBe(false);
  expect(await screen.findByRole("button", { name: strings.playerSkip })).toBeTruthy();
});

test("a cue leaves full screen, so that its pane can be seen", async () => {
  const exit = vi.fn(() => Promise.resolve());
  await playing();
  Object.defineProperty(document, "fullscreenElement", { configurable: true, value: video() });
  Object.defineProperty(document, "exitFullscreen", { configurable: true, value: exit });
  at(10.05);
  expect(exit).toHaveBeenCalledOnce();
  Reflect.deleteProperty(document, "fullscreenElement");
  Reflect.deleteProperty(document, "exitFullscreen");
});
