import { describe, expect, it } from "vitest";

import { ASSIGNMENTS_HREF, pageHref, parse } from "./router";

describe("parse", () => {
  it("opens the submissions on an empty address and on #/submissions", () => {
    expect(parse("")).toEqual({ page: "submissions", number: 1 });
    expect(parse("#/submissions/")).toEqual({ page: "submissions", number: 1 });
  });

  it("opens the assignments page", () => {
    expect(parse(ASSIGNMENTS_HREF)).toEqual({ page: "assignments" });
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

describe("the detail address", () => {
  it("reads a submission's id", () => {
    const id = "00000000-0000-4000-8000-000000000001";
    expect(parse(`#/submissions/${id}`)).toEqual({ page: "submission", version: id });
  });

  it("treats an id that is not a uuid as missing", () => {
    expect(parse("#/submissions/abc")).toEqual({ page: "missing" });
    expect(parse("#/submissions/00000000-0000-4000-8000-00000000000Z")).toEqual({
      page: "missing",
    });
  });
});
