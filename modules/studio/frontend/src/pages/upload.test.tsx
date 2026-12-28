import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { App } from "../App";
import { CSRF_HEADER, forgetToken } from "../api";
import { strings } from "../strings";

afterEach(() => {
  cleanup();
  forgetToken();
  window.location.hash = "";
  vi.unstubAllGlobals();
});

const id = "0b6f3f0e-4b1a-4c43-9d6e-2f6c2f0a9b11";
const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }));
const zip = new File(["zip bytes"], "course.zip", { type: "application/zip" });

type Answer = (url: string, init?: RequestInit) => Promise<Response>;

async function open(posted: () => Promise<Response>) {
  const fetchFn = vi.fn<Answer>((url, init) => {
    if (url === "../lti/session") return json({ csrf_token: "t", launch: {} });
    return init?.method === "POST" ? posted() : json({ packages: [] });
  });
  vi.stubGlobal("fetch", fetchFn);
  render(<App />);
  await screen.findByRole("button", { name: strings.uploadButton });
  return fetchFn;
}

function fillIn(name: string, file: File | null) {
  fireEvent.change(screen.getByLabelText(strings.uploadName), { target: { value: name } });
  if (file !== null) {
    Object.defineProperty(screen.getByLabelText(strings.uploadFile), "files", {
      configurable: true,
      value: [file],
    });
  }
  fireEvent.click(screen.getByRole("button", { name: strings.uploadButton }));
}

const posts = (fetchFn: { mock: { calls: Parameters<Answer>[] } }) =>
  fetchFn.mock.calls.filter(([, init]) => init?.method === "POST");

test("the zip is sent under its name with the CSRF token and the new package opens", async () => {
  const fetchFn = await open(() => json({ id, slug: "intro-course", current: null }, 201));
  fillIn("intro-course", zip);
  await waitFor(() => expect(window.location.hash).toBe(`#/packages/${id}`));
  const [url, init] = posts(fetchFn)[0] ?? [];
  expect(url).toBe("../api/packages?slug=intro-course");
  expect(init?.body).toBe(zip);
  expect((init?.headers as Record<string, string>)[CSRF_HEADER]).toBe("t");
});

test("a refusal shows what the server said and keeps the name", async () => {
  await open(() => json({ error: "slug_taken", message: "Choose another name." }, 409));
  fillIn("intro-course", zip);
  expect((await screen.findByRole("alert")).textContent).toBe("Choose another name.");
  expect((screen.getByLabelText(strings.uploadName) as HTMLInputElement).value).toBe(
    "intro-course",
  );
  expect(window.location.hash).toBe("");
});

test("nothing is sent without a name and a file", async () => {
  const fetchFn = await open(() => json({}, 201));
  fillIn("intro-course", null);
  expect((await screen.findByRole("alert")).textContent).toBe(strings.uploadMissing);
  fillIn("  ", zip);
  expect((await screen.findByRole("alert")).textContent).toBe(strings.uploadMissing);
  expect(posts(fetchFn)).toHaveLength(0);
});
