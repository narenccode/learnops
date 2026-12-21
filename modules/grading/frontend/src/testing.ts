import { vi } from "vitest";

import { answer, fakeRows } from "../dev/fakeApi";

// The pages against the same fake the dev server uses: made-up data only.
export function fakeService(role = "mentor", rows?: number) {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) => {
      const path = url.replace(/^\.\.\//, "/");
      const found =
        rows !== undefined && path.startsWith("/api/courses/")
          ? {
              status: 200,
              body: { page: 1, page_size: 50, total: rows, submissions: fakeRows(rows) },
            }
          : answer(path, role);
      if (found === null) return Promise.reject(new TypeError("not faked"));
      return Promise.resolve(
        new Response(JSON.stringify(found.body), {
          status: found.status,
          headers: { "Content-Type": "application/json" },
        }),
      );
    }),
  );
}
