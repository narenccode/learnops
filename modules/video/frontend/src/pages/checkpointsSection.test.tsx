import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { forgetToken } from "../api";
import { strings } from "../strings";
import type { Checkpoint, LessonDetail } from "../types";
import { CheckpointsSection } from "./CheckpointsSection";
import { LessonDetailPage } from "./LessonDetailPage";

const ID = "0b9f6f0e-3b0a-4c1e-9d7e-2f4b6a1c8d55";
const BASE = `../lessons/${ID}/checkpoints`;

function card(extra: Partial<Checkpoint> = {}): Checkpoint {
  return {
    chapter: 1,
    title: "Variables",
    start: 0,
    end: 120,
    state: "draft",
    questions: [
      {
        question: "What does a variable hold?",
        correct_answer: "A value",
        distractors: ["A loop", "A file"],
        explanation: "",
      },
    ],
    ...extra,
  };
}

interface Call {
  method: string;
  url: string;
  body: unknown;
  csrf: string | null;
}
let calls: Call[];
let cards: Checkpoint[];
let answer: { status: number; body: unknown } | null;

beforeEach(() => {
  forgetToken();
  calls = [];
  cards = [card()];
  answer = null;
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      const headers = new Headers(init?.headers);
      calls.push({
        method,
        url: String(url),
        body: init?.body ? JSON.parse(String(init.body)) : undefined,
        csrf: headers.get("X-LearnOps-CSRF"),
      });
      const json = (b: unknown, status = 200) =>
        Promise.resolve(new Response(JSON.stringify(b), { status }));
      if (String(url).includes("lti/session"))
        return json({ csrf_token: "tok", launch: { role: "mentor" } });
      if (answer !== null && method !== "GET") return json(answer.body, answer.status);
      if (answer !== null && String(url).endsWith("/checkpoints") && answer.status === 404)
        return json(answer.body, 404);
      if (method === "GET" && String(url).endsWith("/checkpoints"))
        return json({ checkpoints: cards, download: cards.some((c) => c.state === "approved") });
      return json({ ok: true });
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const sent = (method: string) => calls.filter((c) => c.method === method);

test("it loads the cards of the lesson and shows them", async () => {
  render(<CheckpointsSection lessonId={ID} />);
  expect(await screen.findByRole("heading", { name: /Variables/ })).toBeTruthy();
  expect(calls[0]?.url).toBe(BASE);
});

test("when the feature is off the section is not shown at all", async () => {
  answer = { status: 404, body: { detail: "Not Found" } };
  const { container } = render(<CheckpointsSection lessonId={ID} />);
  await waitFor(() => expect(calls.length).toBeGreaterThan(0));
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(container.textContent).toBe("");
});

test("an answer that is not a list of cards is ignored, not shown", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(new Response(JSON.stringify({ title: "Intro" }), { status: 200 }))),
  );
  const { container } = render(<CheckpointsSection lessonId={ID} />);
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(container.textContent).toBe("");
});

test("saving sends the edited questions of that chapter with the CSRF header, then loads again", async () => {
  render(<CheckpointsSection lessonId={ID} />);
  const field = await screen.findByDisplayValue("What does a variable hold?");
  fireEvent.change(field, { target: { value: "What does it keep?" } });
  fireEvent.click(screen.getByRole("button", { name: strings.checkpointsSave }));
  await waitFor(() => expect(sent("PATCH")).toHaveLength(1));
  expect(sent("PATCH")[0]?.url).toBe(`${BASE}/1`);
  expect(sent("PATCH")[0]?.csrf).toBe("tok");
  expect(
    (sent("PATCH")[0]?.body as { questions: { question: string }[] }).questions[0]?.question,
  ).toBe("What does it keep?");
  await waitFor(() => expect(sent("GET").filter((c) => c.url === BASE)).toHaveLength(2));
});

test("approving one chapter names it, approving all names none", async () => {
  cards = [card(), card({ chapter: 2, title: "Loops" })];
  render(<CheckpointsSection lessonId={ID} />);
  const approve = await screen.findAllByRole("button", { name: strings.checkpointsApprove });
  fireEvent.click(approve[1] as HTMLElement);
  await waitFor(() => expect(sent("POST")).toHaveLength(1));
  expect(sent("POST")[0]?.url).toBe(`${BASE}/approve`);
  expect(sent("POST")[0]?.body).toEqual({ chapter: 2 });
  fireEvent.click(screen.getByRole("button", { name: strings.checkpointsApproveAll }));
  await waitFor(() => expect(sent("POST")).toHaveLength(2));
  expect(sent("POST")[1]?.body).toBeUndefined();
});

test("drafting all chapters, or one again, queues the job and says it will take a while", async () => {
  cards = [card({ state: "stale" })];
  render(<CheckpointsSection lessonId={ID} />);
  fireEvent.click(await screen.findByRole("button", { name: strings.checkpointsDraftAll }));
  await screen.findByText(strings.checkpointsQueued);
  expect(sent("POST")[0]?.url).toBe(`${BASE}/draft`);
  expect(sent("POST")[0]?.body).toBeUndefined();
  fireEvent.click(screen.getByRole("button", { name: strings.checkpointsDraftAgain }));
  await waitFor(() => expect(sent("POST")).toHaveLength(2));
  expect(sent("POST")[1]?.body).toEqual({ chapter: 1 });
});

test("a refusal is shown in words and the cards stay", async () => {
  render(<CheckpointsSection lessonId={ID} />);
  await screen.findByRole("heading", { name: /Variables/ });
  answer = { status: 409, body: { error: "stale", message: "Draft this chapter again." } };
  fireEvent.click(screen.getByRole("button", { name: strings.checkpointsApproveAll }));
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Draft this chapter again.");
  expect(screen.getByRole("heading", { name: /Variables/ })).toBeTruthy();
});

test("the download link points at the lesson's download and shows once a chapter is approved", async () => {
  cards = [card({ state: "approved" })];
  render(<CheckpointsSection lessonId={ID} />);
  const link = await screen.findByRole("link", { name: strings.checkpointsDownload });
  expect(link.getAttribute("href")).toBe(`${BASE}/download`);
});

function lessonDetail(extra: Partial<LessonDetail>): LessonDetail {
  return {
    id: ID,
    lesson: "m1-l1",
    title: "Intro",
    state: "ready",
    current_step: null,
    failed_step: null,
    error: null,
    steps: [],
    review_state: "approved",
    has_pending: false,
    chapters: [],
    slides: [],
    captions_preview: [],
    summary: "",
    ...extra,
  };
}

function lessonPage(lesson: LessonDetail) {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) => {
      calls.push({ method: init?.method ?? "GET", url: String(url), body: undefined, csrf: null });
      const json = (b: unknown) =>
        Promise.resolve(new Response(JSON.stringify(b), { status: 200 }));
      if (String(url).includes("lti/session"))
        return json({ csrf_token: "t", launch: { role: "mentor" } });
      if (String(url).endsWith("/checkpoints"))
        return json({ checkpoints: [card()], download: false });
      return json(lesson);
    }),
  );
}

test("the lesson page shows the section for an approved, ready lesson", async () => {
  lessonPage(lessonDetail({}));
  render(<LessonDetailPage id={ID} />);
  expect(await screen.findByRole("heading", { name: strings.checkpointsTitle })).toBeTruthy();
  expect(await screen.findByRole("heading", { name: /Variables/ })).toBeTruthy();
});

test("the lesson page does not ask for checkpoints before the lesson is approved or ready", async () => {
  for (const extra of [{ review_state: "draft" as const }, { state: "processing" as const }]) {
    calls = [];
    lessonPage(lessonDetail(extra));
    render(<LessonDetailPage id={ID} />);
    await screen.findByText("Intro");
    expect(calls.some((c) => c.url.endsWith("/checkpoints"))).toBe(false);
    expect(screen.queryByRole("heading", { name: strings.checkpointsTitle })).toBeNull();
    cleanup();
  }
});

test("with the feature off (404) the lesson page shows neither the heading nor the section", async () => {
  const json = (b: unknown, status = 200) =>
    Promise.resolve(new Response(JSON.stringify(b), { status }));
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) => {
      if (String(url).includes("lti/session"))
        return json({ csrf_token: "t", launch: { role: "mentor" } });
      if (String(url).endsWith("/checkpoints")) return json({ detail: "Not Found" }, 404);
      return json(lessonDetail({}));
    }),
  );
  const { container } = render(<LessonDetailPage id={ID} />);
  await screen.findByText("Intro");
  await waitFor(() => expect(screen.queryByText(strings.loading)).toBeNull());
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.queryByRole("heading", { name: strings.checkpointsTitle })).toBeNull();
  expect(container.querySelector("#checkpoints-title")).toBeNull();
  expect(container.querySelector("[aria-labelledby='checkpoints-title']")).toBeNull();
});
