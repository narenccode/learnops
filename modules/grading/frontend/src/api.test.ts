import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, getJson } from "./api";
import { strings } from "./strings";

function answer(status: number, body: unknown, json = true): Response {
  return new Response(json ? JSON.stringify(body) : String(body), {
    status,
    headers: { "Content-Type": json ? "application/json" : "text/html" },
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("getJson", () => {
  it("asks the service under ../api/ with the session cookie", async () => {
    const fetch = vi.fn().mockResolvedValue(answer(200, { ok: true }));
    vi.stubGlobal("fetch", fetch);
    await expect(getJson("session")).resolves.toEqual({ ok: true });
    expect(fetch).toHaveBeenCalledWith("../api/session", { credentials: "same-origin" });
  });

  it("keeps the service's code, message and hint (UI-05)", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        answer(403, {
          code: "course_not_linked",
          message: "Not linked.",
          hint: "Ask the admin.",
        }),
      ),
    );
    const error = await getJson("x").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 403,
      code: "course_not_linked",
      message: "Not linked.",
      hint: "Ask the admin.",
    });
  });

  it("says the session ended on a 401 that is not the service's JSON", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(answer(401, "<html>", false)));
    await expect(getJson("x")).rejects.toMatchObject({
      code: "session",
      message: strings.sessionEnded,
    });
  });

  it("uses its own sentence for a proxy's error page or a network failure", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(answer(502, "<html>Bad gateway</html>", false)),
    );
    await expect(getJson("x")).rejects.toMatchObject({ message: strings.somethingWentWrong });
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(getJson("x")).rejects.toMatchObject({ code: "unreachable" });
  });
});
