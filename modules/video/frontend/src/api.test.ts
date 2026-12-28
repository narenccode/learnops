import { expect, test } from "vitest";

import { API, SESSION_URL } from "./api";

test("the session address is relative, so a path prefix in front of the service is kept", () => {
  expect(SESSION_URL).toBe(`${API}lti/session`);
  expect(SESSION_URL.startsWith("/")).toBe(false);
  // The pages are at <prefix>/app/; the session is at <prefix>/lti/session.
  expect(new URL(SESSION_URL, "https://host.test/learn/video/app/").pathname).toBe(
    "/learn/video/lti/session",
  );
  expect(new URL(SESSION_URL, "https://host.test/app/").pathname).toBe("/lti/session");
});
