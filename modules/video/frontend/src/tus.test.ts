import { beforeEach, expect, test, vi } from "vitest";

import { CSRF_HEADER } from "./api";
import { fingerprint, metadataHeader, upload } from "./tus";

vi.mock("./api", async (original) => ({
  ...(await original<typeof import("./api")>()),
  csrfToken: () => Promise.resolve("csrf-1"),
}));

const file = Object.assign(new Blob(["0123456789"]), { name: "a.mp4", lastModified: 5 });
const metadata = { lesson: "L1", role: "main" };

function memory(): Pick<Storage, "getItem" | "setItem" | "removeItem"> {
  const data = new Map<string, string>();
  return {
    getItem: (k) => data.get(k) ?? null,
    setItem: (k, v) => void data.set(k, v),
    removeItem: (k) => void data.delete(k),
  };
}

const reply = (status: number, headers: Record<string, string> = {}) =>
  new Response(null, { status, headers });
let store = memory();
beforeEach(() => {
  store = memory();
});

test("metadata is base64 of the value, joined by commas", () => {
  expect(metadataHeader({ a: "hi", b: "é" })).toBe("a aGk=,b w6k=");
});

test("a new upload creates, sends the file in chunks with the CSRF header, and forgets the address", async () => {
  const calls: { method: string; offset: string | null; csrf: string | null }[] = [];
  let at = 0;
  const fetchFn = vi.fn((_url: string, init: RequestInit) => {
    const headers = new Headers(init.headers);
    calls.push({
      method: String(init.method),
      offset: headers.get("Upload-Offset"),
      csrf: headers.get(CSRF_HEADER),
    });
    if (init.method === "POST") return Promise.resolve(reply(201, { Location: "/uploads/abc" }));
    at += 4;
    return Promise.resolve(reply(204, { "Upload-Offset": String(Math.min(at, 10)) }));
  });
  const progress: number[] = [];
  await upload({
    endpoint: "/uploads/",
    file,
    metadata,
    chunkBytes: 4,
    store,
    fetchFn: fetchFn as unknown as typeof fetch,
    onProgress: (sent) => progress.push(sent),
  });
  expect(calls.map((c) => c.method)).toEqual(["POST", "PATCH", "PATCH", "PATCH"]);
  expect(calls.map((c) => c.offset)).toEqual([null, "0", "4", "8"]);
  expect(calls.every((c) => c.csrf === "csrf-1")).toBe(true);
  expect(progress.at(-1)).toBe(10);
  expect(store.getItem(fingerprint(file, metadata))).toBeNull();
});

test("a kept address is asked for its offset and the upload carries on from there", async () => {
  store.setItem(fingerprint(file, metadata), "http://x/uploads/abc");
  const offsets: (string | null)[] = [];
  const fetchFn = vi.fn((_url: string, init: RequestInit) => {
    if (init.method === "HEAD") return Promise.resolve(reply(200, { "Upload-Offset": "6" }));
    offsets.push(new Headers(init.headers).get("Upload-Offset"));
    return Promise.resolve(reply(204, { "Upload-Offset": "10" }));
  });
  await upload({
    endpoint: "/uploads/",
    file,
    metadata,
    store,
    fetchFn: fetchFn as unknown as typeof fetch,
    onProgress: () => {},
  });
  expect(offsets).toEqual(["6"]);
  expect(fetchFn.mock.calls.some(([, i]) => (i as RequestInit).method === "POST")).toBe(false);
});

test("a refused creation raises the service's own message", async () => {
  const fetchFn = vi.fn(() =>
    Promise.resolve(
      new Response(JSON.stringify({ message: "Too big. Choose a smaller file." }), { status: 403 }),
    ),
  );
  await expect(
    upload({
      endpoint: "/uploads/",
      file,
      metadata,
      store,
      fetchFn: fetchFn as unknown as typeof fetch,
      onProgress: () => {},
    }),
  ).rejects.toThrow("Too big. Choose a smaller file.");
});

test("a dropped network is tried again with a wait, then succeeds", async () => {
  let n = 0;
  const fetchFn = vi.fn((_url: string, init: RequestInit) => {
    if (init.method === "POST") {
      n += 1;
      return n < 3
        ? Promise.reject(new TypeError("network"))
        : Promise.resolve(reply(201, { Location: "/uploads/abc" }));
    }
    return Promise.resolve(reply(204, { "Upload-Offset": "10" }));
  });
  const sleep = vi.fn(() => Promise.resolve());
  await upload({
    endpoint: "/uploads/",
    file,
    metadata,
    store,
    sleep,
    fetchFn: fetchFn as unknown as typeof fetch,
    onProgress: () => {},
  });
  expect(sleep).toHaveBeenCalledTimes(2);
});
