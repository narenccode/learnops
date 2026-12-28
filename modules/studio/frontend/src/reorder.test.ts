import { expect, test } from "vitest";

import { move } from "./reorder";

test("an item moves up or down by one place, and the original list is not changed", () => {
  const list = ["a", "b", "c"];
  expect(move(list, 1, -1)).toEqual(["b", "a", "c"]);
  expect(move(list, 1, 1)).toEqual(["a", "c", "b"]);
  expect(list).toEqual(["a", "b", "c"]);
});

test("a move past either end, a wrong index or no move gives back the same list", () => {
  const list = ["a", "b", "c"];
  for (const [from, by] of [
    [0, -1],
    [2, 1],
    [-1, 1],
    [3, -1],
    [1, 0],
    [1.5, 1],
  ] as const) {
    expect(move(list, from, by)).toBe(list);
  }
  expect(move([], 0, 1)).toEqual([]);
});
