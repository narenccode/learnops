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

test("the outline of a package has its own address, and only for a real id", () => {
  expect(parse(`#/packages/${id}/outline`)).toEqual({ page: "outline", id });
  expect(parse(`#/packages/${id}/outline/`)).toEqual({ page: "outline", id });
  expect(parse(`#/packages/${id}/outline/x`)).toEqual({ page: "missing" });
  expect(parse("#/packages/nope/outline")).toEqual({ page: "missing" });
});
