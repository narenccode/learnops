import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { forgetToken } from "../api";
import { mediaUrl } from "../media";
import { strings } from "../strings";
import type { LessonDetail } from "../types";
import { LessonDetailPage } from "./LessonDetailPage";
import { time } from "./Chapters";

const ID = "0b9f6f0e-3b0a-4c1e-9d7e-2f4b6a1c8d55";

function detail(extra: Partial<LessonDetail> = {}): LessonDetail {
  return {
    id: ID,
    lesson: "m1-l1",
    title: "Intro",
    state: "ready",
    current_step: null,
    failed_step: null,
    error: null,
    steps: [],
    review_state: "draft",
    has_pending: false,
    chapters: [
      { start: 0, end: 60, title: "Start" },
      { start: 60, end: 120, title: "Next" },
    ],
    slides: [{ t: 5, thumb: "slides/1.jpg" }],
    captions_preview: ["Hello there."],
    summary: "A draft summary of the lesson.",
    folder: "courses/intro/01-a/01-b",
    media_base_url: "https://media.example.test",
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
let lesson: LessonDetail;
let role: string;

beforeEach(() => {
  forgetToken();
  calls = [];
  lesson = detail();
  role = "mentor";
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
      if (String(url).includes("lti/session")) return json({ csrf_token: "tok", launch: { role } });
      if (String(url).endsWith("/snippet"))
        return json({ path: "courses/x", html: "<video></video>" });
      if (method === "PATCH") return json({ changed: 1 });
      if (method === "POST") return json({ ok: true }, 202);
      return json(lesson);
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const sent = (method: string) => calls.filter((c) => c.method === method);

test("a draft says so, offers Approve, and gives no snippet until approved", async () => {
  render(<LessonDetailPage id={ID} />);
  await screen.findByText(strings.reviewDraft);
  fireEvent.click(screen.getByRole("button", { name: strings.approve }));
  await waitFor(() => expect(sent("POST").some((c) => c.url.endsWith("/approve"))).toBe(true));
  expect(sent("POST")[0]?.csrf).toBe("tok");
  expect(screen.getByText(strings.snippetNeedsApproval)).toBeTruthy();
  expect(screen.queryByRole("button", { name: strings.snippetCopy })).toBeNull();
});

test("saving sends only the titles, in order, never the times", async () => {
  render(<LessonDetailPage id={ID} />);
  const field = await screen.findByLabelText(/starts at 1:00/);
  fireEvent.change(field, { target: { value: "Second part" } });
  fireEvent.click(screen.getByRole("button", { name: strings.saveTitles }));
  await waitFor(() => expect(sent("PATCH")).toHaveLength(1));
  expect(sent("PATCH")[0]?.body).toEqual({ titles: ["Start", "Second part"] });
});

test("an approved lesson gives the snippet, which is fetched when the button is pressed", async () => {
  lesson = detail({ review_state: "approved" });
  // `navigator.clipboard` is a getter in this test environment, so it is replaced, not assigned.
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: { writeText: vi.fn(() => Promise.resolve()) },
  });
  render(<LessonDetailPage id={ID} />);
  fireEvent.click(await screen.findByRole("button", { name: strings.snippetCopy }));
  await screen.findByText(strings.snippetCopied);
  expect(calls.some((c) => c.url.endsWith("/snippet"))).toBe(true);
  expect(screen.queryByRole("button", { name: strings.approve })).toBeNull();
});

test("a waiting version offers approve-new and discard", async () => {
  lesson = detail({ review_state: "approved", has_pending: true });
  render(<LessonDetailPage id={ID} />);
  await screen.findByText(strings.pendingTitle);
  fireEvent.click(screen.getByRole("button", { name: strings.discardNew }));
  await waitFor(() =>
    expect(sent("POST").some((c) => c.url.endsWith("/discard-pending"))).toBe(true),
  );
  expect(screen.getByRole("button", { name: strings.approveNew })).toBeTruthy();
});

test("Process again is shown to an administrator only, and asks first", async () => {
  render(<LessonDetailPage id={ID} />);
  await screen.findByText(strings.reviewDraft);
  expect(screen.queryByRole("button", { name: strings.reprocess })).toBeNull();
  cleanup();
  forgetToken();
  role = "administrator";
  vi.stubGlobal(
    "confirm",
    vi.fn(() => true),
  );
  render(<LessonDetailPage id={ID} />);
  fireEvent.click(await screen.findByRole("button", { name: strings.reprocess }));
  await waitFor(() => expect(sent("POST").some((c) => c.url.endsWith("/reprocess"))).toBe(true));
});

test("slides use the media address, and say what to do when it is not set", async () => {
  const { unmount } = render(<LessonDetailPage id={ID} />);
  const image = await screen.findByRole("img");
  expect(image.getAttribute("src")).toBe(
    "https://media.example.test/courses/intro/01-a/01-b/slides/1.jpg",
  );
  unmount();
  lesson = detail({ media_base_url: "" });
  render(<LessonDetailPage id={ID} />);
  await screen.findByText(strings.mediaNotSet);
});

test("a refused change shows the service's words as an alert", async () => {
  (fetch as ReturnType<typeof vi.fn>).mockImplementation((url: string, init?: RequestInit) => {
    const json = (b: unknown, s = 200) =>
      Promise.resolve(new Response(JSON.stringify(b), { status: s }));
    if (String(url).includes("lti/session")) return json({ csrf_token: "tok", launch: { role } });
    if (init?.method === "POST")
      return json({ error: "not_possible", message: "Not ready yet." }, 409);
    return json(lesson);
  });
  render(<LessonDetailPage id={ID} />);
  fireEvent.click(await screen.findByRole("button", { name: strings.approve }));
  expect((await screen.findByRole("alert")).textContent).toBe("Not ready yet.");
});

test("media addresses are only built for a relative path inside the lesson folder", () => {
  const l = detail();
  expect(mediaUrl(l, "720p.mp4")).toBe(
    "https://media.example.test/courses/intro/01-a/01-b/720p.mp4",
  );
  for (const bad of ["../x", "/etc/x", "https://evil.test/x"]) expect(mediaUrl(l, bad)).toBeNull();
  expect(mediaUrl({ folder: "f" }, "a")).toBeNull();
});

test("times read as m:ss and h:mm:ss", () => {
  expect(time(65)).toBe("1:05");
  expect(time(3725)).toBe("1:02:05");
});

test("the summary draft is shown as plain text, so a mentor can check it before approving", async () => {
  lesson = detail({ summary: "A draft summary.\n<b>not bold</b>" });
  render(<LessonDetailPage id={ID} />);
  await screen.findByText(strings.summaryTitle);
  const text = screen.getByText(/A draft summary\./);
  expect(text.textContent).toContain("<b>not bold</b>"); // the tags are shown, never rendered
  expect(text.querySelector("b")).toBeNull();
});

test("a lesson without a summary says why", async () => {
  lesson = detail({ summary: "" });
  render(<LessonDetailPage id={ID} />);
  await screen.findByText(strings.summaryNone);
});
