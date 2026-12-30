import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { forgetToken } from "../api";
import { strings } from "../strings";
import { PlayerPage } from "./PlayerPage";

const ID = "0b9f6f0e-3b0a-4c1e-9d7e-2f4b6a1c8d55";
const BASE = "https://media.example.test";
const LESSON = {
  title: "Intro",
  duration_s: 120,
  mode: "single",
  approved: true,
  poster: null,
  tracks: [{ role: "main", url: `${BASE}/main.mp4`, height: null }],
  captions: [
    { lang: "en", url: `${BASE}/captions.en.vtt` },
    { lang: "kn", url: `${BASE}/captions.kn.vtt` },
  ],
};
const SEGMENTS = [
  { start: 0, end: 30, text: "Welcome to loops" },
  { start: 30, end: 60, text: "<b>A for loop</b>" },
];
let lesson: unknown;
let transcriptStatus: number;

beforeEach(() => {
  forgetToken();
  localStorage.clear();
  lesson = LESSON;
  transcriptStatus = 200;
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) => {
      const json = (b: unknown, status = 200) =>
        Promise.resolve(new Response(JSON.stringify(b), { status }));
      if (String(url).includes("lti/session"))
        return json({ csrf_token: "tok", launch: { role: "mentor", context: { id: "42" } } });
      if (String(url).endsWith("/transcript"))
        return json({ segments: SEGMENTS, message: "none" }, transcriptStatus);
      return json(lesson);
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function open() {
  render(<PlayerPage id={ID} />);
  await screen.findByRole("button", { name: strings.playerPlay });
}
function video(): HTMLVideoElement {
  const found = document.querySelector("video");
  if (found === null) throw new Error("no video");
  return found;
}
const transcript = () => screen.findByRole("list", { name: strings.playerTranscript });
const lines = async () => within(await transcript()).getAllByRole("button");

test("captions are off until a language is chosen", async () => {
  await open();
  expect([...video().querySelectorAll("track")].map((t) => t.getAttribute("srclang"))).toEqual([
    "en",
    "kn",
  ]);
  const tracks = [
    { language: "en", mode: "disabled" },
    { language: "kn", mode: "disabled" },
  ];
  Object.defineProperty(video(), "textTracks", { configurable: true, value: tracks });
  const menu = screen.getByRole("combobox", { name: strings.playerCaptions });
  expect((menu as HTMLSelectElement).value).toBe("");
  fireEvent.change(menu, { target: { value: "kn" } });
  expect(tracks.map((t) => t.mode)).toEqual(["disabled", "showing"]);
  fireEvent.change(menu, { target: { value: "" } });
  expect(tracks.map((t) => t.mode)).toEqual(["disabled", "disabled"]);
});

test("captions from another address are asked for with CORS, others are not", async () => {
  await open();
  expect(video().getAttribute("crossorigin")).toBe("anonymous");
  cleanup();
  lesson = { ...LESSON, captions: [] };
  await open();
  expect(video().getAttribute("crossorigin")).toBeNull();
  expect(screen.queryByRole("combobox", { name: strings.playerCaptions })).toBeNull();
});

test("the transcript marks the present line, seeks on a click and is plain text", async () => {
  await open();
  const [first, second] = await lines();
  expect(first?.getAttribute("aria-current")).toBe("true");
  expect(second?.textContent).toBe("0:30 <b>A for loop</b>");
  fireEvent.click(second as HTMLElement);
  expect(video().currentTime).toBe(30);
  expect((await lines())[1]?.getAttribute("aria-current")).toBe("true");
});

test("search keeps only the matching lines", async () => {
  await open();
  await transcript();
  const box = screen.getByRole("searchbox", { name: strings.playerSearch });
  fireEvent.change(box, { target: { value: "FOR" } });
  expect(await lines()).toHaveLength(1);
  fireEvent.change(box, { target: { value: "zebra" } });
  expect(screen.getByText(strings.playerNoMatch)).toBeTruthy();
});

test("a lesson without a transcript shows no panel", async () => {
  transcriptStatus = 404;
  await open();
  // Whatever else the page asks for, wait until it has asked for the transcript.
  await vi.waitFor(() =>
    expect(vi.mocked(fetch)).toHaveBeenCalledWith(
      expect.stringContaining("player/transcript"),
      expect.anything(),
    ),
  );
  expect(screen.queryByRole("searchbox")).toBeNull();
});
