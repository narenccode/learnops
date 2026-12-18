import { afterEach, expect, test, vi } from "vitest";

import { API, CSRF_HEADER, SESSION_URL, forgetToken, getJson, postJson } from "./api";

afterEach(() => {
  forgetToken();
  vi.unstubAllGlobals();
});

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }));

test("the session address is relative, so a path prefix in front of the service is kept", () => {
  expect(SESSION_URL).toBe(`${API}lti/session`);
  expect(new URL(SESSION_URL, "https://host.test/learn/studio/app/").pathname).toBe(
    "/learn/studio/lti/session",
  );
});

test("a change sends the CSRF token of the session, a read does not need it", async () => {
  const fetchFn = vi.fn((url: string) =>
    String(url).includes("lti/session") ? json({ csrf_token: "tok" }) : json({ ok: true }),
  );
  vi.stubGlobal("fetch", fetchFn);
  await getJson("api/packages");
  expect(fetchFn).toHaveBeenCalledTimes(1);
  await postJson("api/packages", { a: 1 });
  const write = fetchFn.mock.calls.at(-1) as unknown as [string, RequestInit];
  expect(new Headers(write[1].headers).get(CSRF_HEADER)).toBe("tok");
});

test("a refusal shows the service's message, and an unreadable one a general message", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => json({ error: "x", message: "Pick a smaller file." }, 413)),
  );
  await expect(getJson("api/packages")).rejects.toThrow("Pick a smaller file.");
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(new Response("nope", { status: 500 }))),
  );
  await expect(getJson("api/packages")).rejects.toThrow(/Something went wrong/);
});

test("a session that has ended says to open Studio again", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => json({}, 401)),
  );
  await expect(postJson("api/packages")).rejects.toThrow(/Open Studio again/);
});

test("a failed read of the session is tried again next time, not remembered", async () => {
  let reads = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) => {
      if (!String(url).includes("lti/session")) return json({ ok: true });
      reads += 1;
      return reads === 1 ? json({}, 503) : json({ csrf_token: "second" });
    }),
  );
  await expect(postJson("api/packages")).rejects.toThrow();
  await postJson("api/packages");
  expect(reads).toBe(2);
});
