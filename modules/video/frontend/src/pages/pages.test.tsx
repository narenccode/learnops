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
        summary: "",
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

test("a lost answer to creation: the lesson waiting for its file is found in the list and used", async () => {
  const data = new Map<string, string>();
  const store = {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => void data.set(k, v),
  };
  const item = (id: string, lesson: string, title: string, state: string) => ({
    id,
    lesson,
    title,
    state,
    current_step: null,
    failed_step: null,
    error: null,
  });
  const answer = (lessons: unknown[]) =>
    vi.fn((url: string, init?: RequestInit) => {
      if (String(url).includes("session")) return json({ csrf_token: "t" });
      if (init?.method === "POST") return json({ error: "lesson_exists", message: "exists" }, 409);
      return json({ lessons });
    });
  vi.stubGlobal(
    "fetch",
    answer([
      item("A", "01-intro/01-welcome", "Welcome", "ready"),
      item("L7", "01-intro/02-first-steps", "First steps", "uploading"),
    ]),
  );
  const found = await createOrFind(
    { ...form, moduleNumber: "1", lessonNumber: "2", lessonTitle: " First   steps " },
    store,
  );
  expect(found.id).toBe("L7");
  expect(data.size).toBe(1); // kept, so a reload does not need the list again

  // Two candidates, a finished lesson, or other numbers: not guessed, the service's message is shown.
  for (const lessons of [
    [item("a", "01-i/02-x", "T", "uploading"), item("b", "01-j/02-y", "T", "uploading")],
    [item("a", "01-i/02-x", "T", "ready")],
    [item("a", "03-i/02-x", "T", "uploading")],
  ]) {
    vi.stubGlobal("fetch", answer(lessons));
    await expect(
      createOrFind(
        { ...form, moduleNumber: "1", lessonNumber: "2", lessonTitle: "T" },
        { getItem: () => null, setItem: () => {} },
      ),
    ).rejects.toThrow("exists");
  }
});
