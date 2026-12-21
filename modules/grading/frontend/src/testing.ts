import { vi } from "vitest";

import { fakeRows, FakeService } from "../dev/fakeApi";
import { forgetSession } from "./api";

export interface SentRequest {
  method: string;
  path: string;
  headers: Record<string, string>;
  body: unknown;
}

/** The pages against the same fake the dev server uses: made-up data only. `rows` replaces the list with
 * that many rows (0 for an empty course). Returns the requests sent, in order. */
export function fakeService(role = "mentor", rows?: number): SentRequest[] {
  forgetSession();
  const fake = new FakeService(role);
  const sent: SentRequest[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) => {
      const path = url.replace(/^\.\.\//, "/");
      const method = init?.method ?? "GET";
      const headers: Record<string, string> = {};
      for (const [name, value] of Object.entries((init?.headers ?? {}) as Record<string, string>)) {
        headers[name.toLowerCase()] = value;
      }
      const raw = typeof init?.body === "string" ? init.body : "";
      sent.push({ method, path, headers, body: raw === "" ? undefined : JSON.parse(raw) });
      const found =
        rows !== undefined && method === "GET" && path.startsWith("/api/courses/6/submissions?")
          ? {
              status: 200,
              body: { page: 1, page_size: 50, total: rows, submissions: fakeRows(rows) },
            }
          : fake.handle(method, path, headers, raw);
      if (found === null) return Promise.reject(new TypeError("not faked"));
      return Promise.resolve(
        new Response(JSON.stringify(found.body), {
          status: found.status,
          headers: { "Content-Type": "application/json" },
        }),
      );
    }),
  );
  return sent;
}
