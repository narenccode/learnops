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
  mode: "dual",
  approved: true,
  poster: null,
  tracks: ["main", "camera", "screen"].map((role) => ({
    role,
    url: `${BASE}/${role}.mp4`,
    height: null,
  })),
  chapters: [
    { start: 0, end: 60, title: "Welcome" },
    { start: 60, end: 120, title: "<b>Loops</b>" },
  ],
  slides: [
    { t: 0, url: `${BASE}/s1.jpg`, text: "Title slide" },
    { t: 40, url: `${BASE}/s2.jpg`, text: null },
    { t: 90, url: `${BASE}/s3.jpg`, text: null },
  ],
};
let answer: typeof LESSON | Omit<typeof LESSON, "chapters" | "slides">;

beforeEach(() => {
  forgetToken();
  localStorage.clear();
  answer = LESSON;
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) => {
      const body = String(url).includes("lti/session")
        ? { csrf_token: "tok", launch: { role: "mentor", context: { id: "42" } } }
        : answer;
      return Promise.resolve(new Response(JSON.stringify(body)));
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
const videos = () => [...document.querySelectorAll("video")];
const list = (name: string) => within(screen.getByRole("list", { name }));
const slides = () => list(strings.playerSlides).getAllByRole("button");
const chapters = () => list(strings.playerChapters).getAllByRole("button");
const current = (buttons: HTMLElement[]) => buttons.map((b) => b.getAttribute("aria-current"));
const moveTo = (seconds: number) =>
  fireEvent.change(screen.getByRole("slider", { name: strings.playerSeek }), {
    target: { value: String(seconds) },
  });

test("each slide has a thumbnail, and choosing one moves both videos", async () => {
  await open();
  expect(slides().map((b) => b.querySelector("img")?.getAttribute("src"))).toEqual(
    LESSON.slides.map((s) => s.url),
  );
  expect(slides()[0]?.querySelector("img")?.getAttribute("alt")).toBe("Title slide");
  expect(slides()[1]?.querySelector("img")?.getAttribute("alt")).toBe("Slide at 0:40");
  fireEvent.click(slides()[1] as HTMLElement);
  expect(videos().map((v) => v.currentTime)).toEqual([40, 40]);
});

test("the slide and chapter at the present time are marked", async () => {
  await open();
  moveTo(70);
  expect(current(slides())).toEqual([null, "true", null]);
  expect(current(chapters())).toEqual([null, "true"]);
});

test("arrow keys move between slides", async () => {
  await open();
  slides()[0]?.focus();
  fireEvent.keyDown(slides()[0] as HTMLElement, { key: "ArrowRight" });
  expect(document.activeElement).toBe(slides()[1]);
  fireEvent.keyDown(slides()[1] as HTMLElement, { key: "ArrowLeft" });
  expect(document.activeElement).toBe(slides()[0]);
});

test("choosing a chapter seeks, and titles stay plain text", async () => {
  await open();
  expect(chapters()[1]?.textContent).toBe("1:00 <b>Loops</b>");
  fireEvent.click(chapters()[1] as HTMLElement);
  expect(videos().map((v) => v.currentTime)).toEqual([60, 60]);
});

test("the seek bar has a mark at each chapter start", async () => {
  await open();
  const bar = screen.getByRole("slider", { name: strings.playerSeek });
  const marks = document.getElementById(bar.getAttribute("list") ?? "");
  expect([...(marks?.querySelectorAll("option") ?? [])].map((o) => o.value)).toEqual(["0", "60"]);
});

test("a lesson without slides or chapters shows neither list", async () => {
  const bare: Partial<typeof LESSON> = { ...LESSON };
  delete bare.chapters;
  delete bare.slides;
  answer = bare as typeof answer;
  await open();
  expect(screen.queryByRole("list")).toBeNull();
});
