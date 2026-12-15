import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { StatusList } from "./StatusList";
import { LessonDetailPage } from "./LessonDetailPage";
import { createOrFind, problem } from "./UploadPage";
import { strings } from "../strings";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }));

test("the list shows each lesson with its state in words and a link, and a retry only when failed", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      json({
        lessons: [
          {
            id: "a",
            lesson: "m1-l1",
            title: "Intro",
            state: "ready",
            current_step: null,
            failed_step: null,
            error: null,
          },
          {
            id: "b",
            lesson: "m1-l2",
            title: "Next",
            state: "failed",
            current_step: null,
            failed_step: "slides",
            error: "ffmpeg stopped.",
          },
        ],
      }),
    ),
  );
  render(<StatusList />);
  await screen.findByText("Intro");
  expect(screen.getByText(strings.states.ready)).toBeTruthy();
  expect(screen.getByText(/Failed/).textContent).toContain("Finding slides");
  expect(screen.getByText("ffmpeg stopped.")).toBeTruthy();
  expect(screen.getAllByRole("button", { name: strings.retry })).toHaveLength(1);
  expect(screen.getAllByRole("link", { name: strings.open })).toHaveLength(2);
});

test("an empty course says what to do next", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => json({ lessons: [] })),
  );
  render(<StatusList />);
  expect(await screen.findByText(strings.lessonsEmpty)).toBeTruthy();
});

test("a refused list shows the service's message as an alert", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => json({ error: "session_ended", message: "Open Video again." }, 401)),
  );
  render(<StatusList />);
  expect((await screen.findByRole("alert")).textContent).toBe("Open Video again.");
});

test("the lesson page lists its steps", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      json({
        id: "a",
        lesson: "m1-l1",
        title: "Intro",
        state: "ready",
        current_step: null,
        failed_step: null,
        error: null,
        steps: [{ name: "transcode", state: "done", attempts: 1, error: null }],
        review_state: "draft",
        has_pending: false,
        chapters: [],
        slides: [],
        captions_preview: [],
      }),
    ),
  );
  render(<LessonDetailPage id="a" />);
  await waitFor(() => expect(screen.getByText("Making the video")).toBeTruthy());
});

const form = { moduleNumber: "1", moduleTitle: "Basics", lessonNumber: "2", lessonTitle: "Intro" };
const video = new File(["x"], "a.mp4");

test("the form says what is wrong, in order: file, numbers, titles", () => {
  expect(problem(form, undefined)).toBe(strings.chooseVideo);
  expect(problem({ ...form, moduleNumber: "0" }, video)).toBe(strings.fixNumbers);
  expect(problem({ ...form, lessonNumber: "100" }, video)).toBe(strings.fixNumbers);
  expect(problem({ ...form, lessonTitle: " " }, video)).toBe(strings.fixTitles);
  expect(problem(form, video)).toBeNull();
});

test("the lesson made by a first try is found again when the form is sent a second time", async () => {
  const data = new Map<string, string>();
  const store = {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => void data.set(k, v),
  };
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) =>
      String(url).includes("session")
        ? json({ csrf_token: "t" })
        : json({ id: "L9", lesson: "m1-l2", folder: "x" }, 201),
    ),
  );
  const first = await createOrFind(form, store);
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) =>
      String(url).includes("session")
        ? json({ csrf_token: "t" })
        : json({ error: "lesson_exists", message: "exists" }, 409),
    ),
  );
  expect(await createOrFind(form, store)).toEqual(first);
});
