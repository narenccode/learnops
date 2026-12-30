import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { forgetToken } from "../api";
import { strings } from "../strings";
import { PlayerPage } from "./PlayerPage";

const ID = "0b9f6f0e-3b0a-4c1e-9d7e-2f4b6a1c8d55";
let cues: unknown[];
let activity: unknown;

beforeEach(() => {
  forgetToken();
  localStorage.clear();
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
