import { afterEach, expect, test, vi } from "vitest";

import { ApiError } from "../api";
import { loadChunkBytes } from "./uploadSettings";
import { strings } from "../strings";

afterEach(() => vi.unstubAllGlobals());

const answer = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }));

test("the part size is the one the service says, read from its own address", async () => {
  const fetchFn = vi.fn(
    (...args: [string, RequestInit?]) =>
      args && answer({ chunk_bytes: 50 * 1024 * 1024, max_bytes: 4 * 1024 ** 3 }),
  );
  vi.stubGlobal("fetch", fetchFn);
  expect(await loadChunkBytes()).toBe(50 * 1024 * 1024);
  expect(fetchFn.mock.calls[0]?.[0]).toBe("../upload-settings");
});

test("a refusal, a missing size or a size that is not a whole positive number stops the upload with words", async () => {
  for (const body of [
    {},
    { chunk_bytes: "90" },
    { chunk_bytes: 0 },
    { chunk_bytes: -1 },
    { chunk_bytes: 1.5 },
  ]) {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => answer(body)),
    );
    await expect(loadChunkBytes()).rejects.toThrow(strings.uploadSettingsBad);
  }
  vi.stubGlobal(
    "fetch",
    vi.fn(() => answer({ error: "session_ended", message: "Sign in again." }, 401)),
  );
  await expect(loadChunkBytes()).rejects.toBeInstanceOf(ApiError);
});

test("a size above what a browser can slice is not accepted", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => answer({ chunk_bytes: 2 ** 53 })),
  );
  await expect(loadChunkBytes()).rejects.toThrow(strings.uploadSettingsBad);
});
