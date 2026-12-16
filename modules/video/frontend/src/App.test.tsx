import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { App } from "./App";
import { strings } from "./strings";

afterEach(cleanup); // vitest does not clean up a rendered page by itself

test("the page has a title, a main area and a link to skip to it", () => {
  render(<App />);
  expect(screen.getByRole("heading", { level: 1, name: strings.appName })).toBeTruthy();
  expect(screen.getByRole("main")).toBeTruthy();
  const skip = screen.getByRole("link", { name: strings.skipToContent });
  expect(skip.getAttribute("href")).toBe("#content");
});

test("the main area says what the pages are for and what to do now", () => {
  render(<App />);
  expect(screen.getByText(strings.intro)).toBeTruthy();
});
