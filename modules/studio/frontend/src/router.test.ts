import { expect, test } from "vitest";

import { parse } from "./router";

const id = "0b6f3f0e-4b1a-4c43-9d6e-2f6c2f0a9b11";

test("the list is the home page and #/packages", () => {
  expect(parse("")).toEqual({ page: "packages" });
  expect(parse("#/packages/")).toEqual({ page: "packages" });
});

test("only a real package id opens a package; anything else is missing", () => {
  expect(parse(`#/packages/${id}`)).toEqual({ page: "package", id });
  for (const bad of ["#/packages/..%2f", "#/packages/abc", `#/packages/${id}/x`, "#/other"]) {
    expect(parse(bad)).toEqual({ page: "missing" });
  }
});
