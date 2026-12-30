import { expect, test } from "vitest";

import { correction, SPEEDS } from "./sync";

test("the speeds are 0.5 to 2 in steps of 0.25", () => {
  expect(SPEEDS).toEqual([0.5, 0.75, 1, 1.25, 1.5, 1.75, 2]);
});

test("within 60 ms the follower plays at the chosen speed", () => {
  expect(correction(10, 10.05, 1.5)).toEqual({ rate: 1.5 });
  expect(correction(10, 9.95, 1.5)).toEqual({ rate: 1.5 });
});

test("between 60 and 100 ms its speed is nudged towards the master", () => {
  expect(correction(10, 9.92, 1)).toEqual({ rate: 1.05 }); // behind: faster
  expect(correction(10, 10.08, 2)).toEqual({ rate: 1.9 }); // ahead: slower
});

test("above 100 ms it is moved to the master's time", () => {
  expect(correction(10, 9.5, 1.25)).toEqual({ rate: 1.25, time: 10 });
  expect(correction(10, 10.2, 1)).toEqual({ rate: 1, time: 10 });
});
