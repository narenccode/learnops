import { describe, expect, it } from "vitest";

import { pageHref, parse } from "./router";

describe("parse", () => {
  it("opens the submissions on an empty address and on #/submissions", () => {
    expect(parse("")).toEqual({ page: "submissions", number: 1 });
    expect(parse("#/submissions/")).toEqual({ page: "submissions", number: 1 });
  });

  it("reads a page number", () => {
    expect(parse("#/submissions/page/3")).toEqual({ page: "submissions", number: 3 });
  });

  it.each(["#/submissions/page/0", "#/submissions/page/x", "#/submissions/page/-1", "#/other"])(
    "treats %s as a missing page, never an error",
    (hash) => {
      expect(parse(hash)).toEqual({ page: "missing" });
    },
  );

  it("links page 1 without a number, and back again", () => {
    expect(pageHref(1)).toBe("#/submissions");
    expect(parse(pageHref(4))).toEqual({ page: "submissions", number: 4 });
  });
});
