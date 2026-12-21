import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { App } from "../App";
import { CSRF_HEADER, forgetToken } from "../api";
import { parse } from "../router";
import { fill, strings } from "../strings";

afterEach(() => {
  cleanup();
  forgetToken();
  window.location.hash = "";
  vi.unstubAllGlobals();
});

const id = "0b6f3f0e-4b1a-4c43-9d6e-2f6c2f0a9b11";
const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }));
const body = (over: Record<string, unknown> = {}) => ({
  package_id: id,
  version: 3,
  idnumber: "wk-01-guide",
  type: "page",
  title: "Guide",
  points: null,
  section: { number: 4, title: "Basics" },
  has_body: true,
  body: "# Hello",
  ...over,
});
const saved = (number: number, changed = true) => ({
  package_id: id,
  version: { number, content_hash: "h", created_at: "2026-12-17T10:00:00Z" },
  changed,
});

type Call = [string, RequestInit | undefined];

/** The service, answering by method and address. `put` and `post` give the answer for a save and a render. */
function open(
  opening: unknown,
  answers: { put?: () => Promise<Response>; post?: () => Promise<Response> } = {},
  idnumber = "wk-01-guide",
  status = 200,
) {
  window.location.hash = `#/packages/${id}/activities/${encodeURIComponent(idnumber)}`;
  const fetchFn = vi.fn<(...args: unknown[]) => Promise<Response>>((url, init) => {
    const method = (init as RequestInit | undefined)?.method ?? "GET";
    if (String(url).includes("lti/session")) return json({ csrf_token: "tok" });
    if (method === "PUT") return answers.put?.() ?? json(saved(4));
    if (method === "POST") return answers.post?.() ?? json({ html: "", problems: [], removed: [] });
    return json(opening, status);
  });
  vi.stubGlobal("fetch", fetchFn);
  render(<App />);
  return fetchFn;
}

const calls = (fetchFn: ReturnType<typeof open>, method: string): Call[] =>
  (fetchFn.mock.calls as unknown as Call[]).filter((call) => (call[1]?.method ?? "GET") === method);

const box = async () =>
  (await screen.findByLabelText(strings.itemTextLabel)) as HTMLTextAreaElement;
const type = (field: HTMLTextAreaElement, text: string) =>
  fireEvent.change(field, { target: { value: text } });
const save = () => fireEvent.click(screen.getByRole("button", { name: strings.save }));

test("an activity opens from its address, found by idnumber, and shows its text", async () => {
  expect(parse(`#/packages/${id}/activities/wk-01-guide`)).toEqual({
    page: "activity",
    id,
    idnumber: "wk-01-guide",
  });
  expect(parse(`#/packages/${id}/activities/a%20b%2Fc`)).toEqual({
    page: "activity",
    id,
    idnumber: "a b/c",
  });
  for (const bad of ["%", "%00", "a/b", "x".repeat(101)]) {
    expect(parse(`#/packages/${id}/activities/${bad}`)).toEqual({ page: "missing" });
  }
  const fetchFn = open(body());
  expect((await box()).value).toBe("# Hello");
  expect(fetchFn.mock.calls[0]?.[0]).toBe(`../api/packages/${id}/activities/wk-01-guide`);
  expect(
    screen.getByRole("heading", { name: fill(strings.itemTitle, { title: "Guide" }) }),
  ).toBeTruthy();
});

test("an idnumber with odd characters is encoded, never put into the address as it is", async () => {
  const fetchFn = open(body({ idnumber: "a b/c" }), {}, "a b/c");
  await box();
  expect(fetchFn.mock.calls[0]?.[0]).toBe(`../api/packages/${id}/activities/a%20b%2Fc`);
});

test("save sends the text as plain text with the version it was opened at and the CSRF token", async () => {
  const fetchFn = open(body());
  type(await box(), "# Changed\n\nÅ");
  save();
  expect(await screen.findByText(fill(strings.savedVersion, { number: 4 }))).toBeTruthy();
  const [url, init] = calls(fetchFn, "PUT")[0] as Call;
  expect(url).toBe(`../api/packages/${id}/activities/wk-01-guide?base=3`);
  expect(init?.body).toBe("# Changed\n\nÅ");
  const headers = new Headers(init?.headers);
  expect(headers.get(CSRF_HEADER)).toBe("tok");
  expect(headers.get("Content-Type")).toMatch(/^text\/plain/);
});

test("focus comes back to Save after saving, which disables it", async () => {
  open(body());
  const field = await box();
  type(field, "Changed.");
  const button = screen.getByRole("button", { name: strings.save });
  button.focus();
  save();
  loseFocus(); // a browser drops focus from a disabled button; jsdom does not
  await waitFor(() => expect(document.activeElement).toBe(button));
});

test("after a real change the next save builds on the new version; no change keeps the same one", async () => {
  let next = saved(4);
  const fetchFn = open(body(), { put: () => json(next) });
  type(await box(), "one");
  save();
  await screen.findByText(fill(strings.savedVersion, { number: 4 }));
  next = saved(4, false);
  type(await box(), "two");
  save();
  await screen.findByText(strings.savedSame);
  type(await box(), "three");
  save();
  await waitFor(() => expect(calls(fetchFn, "PUT")).toHaveLength(3));
  const urls = calls(fetchFn, "PUT").map((call) => call[0]);
  expect(urls.map((u) => u.split("base=")[1])).toEqual(["3", "4", "4"]);
});

test("a save made after someone else saved shows the message, keeps the text and stops saving", async () => {
  const message = "Someone saved after you opened this. Reload the page.";
  open(body(), { put: () => json({ error: "version_conflict", message }, 409) });
  const field = await box();
  type(field, "my edit");
  save();
  expect(await screen.findByText(message)).toBeTruthy();
  expect(field.value).toBe("my edit"); // the author's work is not thrown away
  expect((screen.getByRole("button", { name: strings.save }) as HTMLButtonElement).disabled).toBe(
    true,
  );
  expect(screen.getByRole("button", { name: strings.reload })).toBeTruthy();
});

test("any other refusal shows the service's own message and leaves saving possible", async () => {
  const message = "This activity is protected. Edit it outside Studio.";
  open(body(), { put: () => json({ error: "activity_protected", message }, 403) });
  type(await box(), "x");
  save();
  expect(await screen.findByText(message)).toBeTruthy();
  expect((screen.getByRole("button", { name: strings.save }) as HTMLButtonElement).disabled).toBe(
    false,
  );
});

test("unsaved changes are named, and are gone once saved", async () => {
  open(body());
  const field = await box();
  expect(screen.queryByText(strings.unsaved)).toBeNull();
  type(field, "changed");
  expect(screen.getByText(strings.unsaved)).toBeTruthy();
  save();
  await screen.findByText(fill(strings.savedVersion, { number: 4 }));
  expect(screen.queryByText(strings.unsaved)).toBeNull();
});

test("a text over 1 MiB is not sent, and says so", async () => {
  const fetchFn = open(body());
  type(await box(), "a".repeat(1024 * 1024 + 1));
  expect(screen.getByText(fill(strings.tooLong, { limit: 1024 }))).toBeTruthy();
  expect((screen.getByRole("button", { name: strings.save }) as HTMLButtonElement).disabled).toBe(
    true,
  );
  expect(calls(fetchFn, "PUT")).toHaveLength(0);
});

test("the limit counts bytes, not characters", async () => {
  open(body());
  type(await box(), "é".repeat(512 * 1024 + 1)); // 1 MiB + 2 bytes in UTF-8
  expect(screen.getByText(fill(strings.tooLong, { limit: 1024 }))).toBeTruthy();
});

test("an activity with no text file offers no box and no save", async () => {
  const fetchFn = open(body({ has_body: false, body: "" }));
  expect(await screen.findByText(strings.noBody)).toBeTruthy();
  expect(screen.queryByLabelText(strings.itemTextLabel)).toBeNull();
  expect(screen.queryByRole("button", { name: strings.save })).toBeNull();
  expect(calls(fetchFn, "PUT")).toHaveLength(0);
});

test("preview sends the text in the box, saved or not, and shows it in a frame that runs no script", async () => {
  const fetchFn = open(body(), {
    post: () => json({ html: "<h1>Changed</h1>", problems: [], removed: ["script"] }),
  });
  type(await box(), "# Changed");
  fireEvent.click(screen.getByRole("button", { name: strings.tabPreview }));
  const frame = (await screen.findByTitle(strings.tabPreview)) as HTMLIFrameElement;
  expect(frame.getAttribute("sandbox")).toBe("");
  expect(frame.getAttribute("srcdoc")).toContain("<h1>Changed</h1>");
  expect(screen.getByText(fill(strings.removedNote, { names: "script" }))).toBeTruthy();
  const [url, init] = calls(fetchFn, "POST")[0] as Call;
  expect(url).toBe("../api/render");
  expect(JSON.parse(String(init?.body))).toEqual({ text: "# Changed", assignment_points: null });
  expect(new Headers(init?.headers).get(CSRF_HEADER)).toBe("tok");
  expect(calls(fetchFn, "PUT")).toHaveLength(0); // a preview saves nothing
});

test("an assignment is previewed with its points, so the marking table is checked against them", async () => {
  const fetchFn = open(body({ type: "assignment", points: 25 }));
  await box();
  fireEvent.click(screen.getByRole("button", { name: strings.tabPreview }));
  await waitFor(() => expect(calls(fetchFn, "POST")).toHaveLength(1));
  const [, init] = calls(fetchFn, "POST")[0] as Call;
  expect(JSON.parse(String(init?.body))).toMatchObject({ assignment_points: 25 });
});

test("problems in the previewed text are listed with what to fix, and a refused preview says why", async () => {
  open(body(), {
    post: () =>
      json({
        html: "<p>x</p>",
        problems: [
          { code: "marking_table", message: "No marking table.", fix_hint: "Add one.", row: null },
        ],
        removed: [],
      }),
  });
  await box();
  fireEvent.click(screen.getByRole("button", { name: strings.tabPreview }));
  expect(
    await screen.findByText(
      fill(strings.problemPlain, { message: "No marking table.", hint: "Add one." }),
    ),
  ).toBeTruthy();
  cleanup();
  forgetToken();
  const message = "The text is longer than 64 KB, so it was not previewed.";
  open(body(), { post: () => json({ error: "render_too_large", message }, 413) });
  await box();
  fireEvent.click(screen.getByRole("button", { name: strings.tabPreview }));
  expect(await screen.findByText(message)).toBeTruthy();
});

test("going back to Write keeps the text that was typed", async () => {
  open(body());
  type(await box(), "kept");
  fireEvent.click(screen.getByRole("button", { name: strings.tabPreview }));
  await screen.findByTitle(strings.tabPreview).catch(() => null);
  fireEvent.click(screen.getByRole("button", { name: strings.tabWrite }));
  expect((await box()).value).toBe("kept");
});

test("an activity the service does not know shows its message and a way back", async () => {
  open(
    { error: "activity_not_found", message: "No activity has that id. Go back to the outline." },
    {},
    "wk-01-guide",
    404,
  );
  expect(await screen.findByText(/No activity has that id/)).toBeTruthy();
  expect(screen.getByRole("link", { name: strings.backToOutline })).toBeTruthy();
});

test("the outline links each activity to its form by idnumber", async () => {
  window.location.hash = `#/packages/${id}/outline`;
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      json({
        package_id: id,
        sections: [
          {
            number: 1,
            title: "Start",
            idnumber: "w1",
            activities: [{ type: "page", idnumber: "a b", title: "Item", points: null }],
          },
        ],
      }),
    ),
  );
  render(<App />);
  const link = (await screen.findByRole("link", {
    name: fill(strings.editActivity, { title: "Item" }),
  })) as HTMLAnchorElement;
  expect(link.getAttribute("href")).toBe(`#/packages/${id}/activities/a%20b`);
});

test("an assignment without points is previewed as ungraded, so no marking table is asked for", async () => {
  const fetchFn = open(body({ type: "assignment", points: null }));
  await box();
  fireEvent.click(screen.getByRole("button", { name: strings.tabPreview }));
  await waitFor(() => expect(calls(fetchFn, "POST")).toHaveLength(1));
  const [, init] = calls(fetchFn, "POST")[0] as Call;
  expect(JSON.parse(String(init?.body))).toEqual({ text: "# Hello", assignment_points: null });
});

test("a move inside Studio with unsaved text asks first, and staying keeps the text and the address", async () => {
  const confirmFn = vi.fn(() => false);
  vi.stubGlobal("confirm", confirmFn);
  open(body());
  const field = await box();
  type(field, "my work");
  const here = window.location.hash;
  window.location.hash = `#/packages/${id}/outline`;
  await waitFor(() => expect(confirmFn).toHaveBeenCalledWith(strings.leaveAsk));
  await waitFor(() => expect(window.location.hash).toBe(here));
  expect(((await box()) as HTMLTextAreaElement).value).toBe("my work");
});

test("choosing to leave goes on, and a form with nothing unsaved never asks", async () => {
  const confirmFn = vi.fn(() => true);
  vi.stubGlobal("confirm", confirmFn);
  open(body(), {}, "wk-01-guide");
  const field = await box();
  type(field, "gone");
  window.location.hash = `#/packages/${id}/outline`;
  await waitFor(() => expect(screen.queryByLabelText(strings.itemTextLabel)).toBeNull());
  expect(confirmFn).toHaveBeenCalledTimes(1);
  cleanup();
  forgetToken();
  confirmFn.mockClear();
  open(body());
  await box();
  window.location.hash = `#/packages/${id}/outline`;
  await waitFor(() => expect(screen.queryByLabelText(strings.itemTextLabel)).toBeNull());
  expect(confirmFn).not.toHaveBeenCalled();
});

test("after a save the form is clean again and a move does not ask", async () => {
  const confirmFn = vi.fn(() => false);
  vi.stubGlobal("confirm", confirmFn);
  open(body());
  type(await box(), "saved text");
  save();
  await screen.findByText(fill(strings.savedVersion, { number: 4 }));
  window.location.hash = `#/packages/${id}/outline`;
  await waitFor(() => expect(screen.queryByLabelText(strings.itemTextLabel)).toBeNull());
  expect(confirmFn).not.toHaveBeenCalled();
});

test("a slow older preview answer does not replace the newer one", async () => {
  const slow: { resolve: (r: Response) => void } = { resolve: () => undefined };
  let posts = 0;
  open(body(), {
    post: () => {
      posts += 1;
      if (posts === 1) {
        return new Promise<Response>((resolve) => (slow.resolve = resolve));
      }
      return json({ html: "<p>NEW</p>", problems: [], removed: [] });
    },
  });
  type(await box(), "first");
  fireEvent.click(screen.getByRole("button", { name: strings.tabPreview }));
  await waitFor(() => expect(posts).toBe(1));
  fireEvent.click(screen.getByRole("button", { name: strings.tabWrite }));
  type(await box(), "second");
  fireEvent.click(screen.getByRole("button", { name: strings.tabPreview }));
  const frame = (await screen.findByTitle(strings.tabPreview)) as HTMLIFrameElement;
  expect(frame.getAttribute("srcdoc")).toContain("NEW");
  slow.resolve(new Response(JSON.stringify({ html: "<p>OLD</p>", problems: [], removed: [] })));
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(
    (screen.getByTitle(strings.tabPreview) as HTMLIFrameElement).getAttribute("srcdoc"),
  ).toContain("NEW");
});

function loseFocus() {
  const other = document.body.appendChild(document.createElement("button"));
  other.focus();
  other.remove();
}
