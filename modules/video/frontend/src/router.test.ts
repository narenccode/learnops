import { expect, test } from "vitest";

import { parse } from "./router";

const ID = "0b9f6f0e-3b0a-4c1e-9d7e-2f4b6a1c8d55";

test("the empty address and /lessons are the lesson list", () => {
  expect(parse("")).toEqual({ page: "lessons" });
  expect(parse("#/lessons/")).toEqual({ page: "lessons" });
});

test("a lesson page needs a real lesson id", () => {
  expect(parse(`#/lessons/${ID}`)).toEqual({ page: "lesson", id: ID });
  expect(parse("#/lessons/../../etc")).toEqual({ page: "missing" });
  expect(parse("#/lessons/12")).toEqual({ page: "missing" });
});

test("the upload page and an unknown address", () => {
  expect(parse("#/upload")).toEqual({ page: "upload" });
  expect(parse("#/nope")).toEqual({ page: "missing" });
});
