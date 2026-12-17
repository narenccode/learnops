import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { App } from "./App";
import { strings } from "./strings";

afterEach(() => {
  cleanup(); // vitest does not clean up a rendered page by itself
  window.location.hash = "";
  vi.unstubAllGlobals();
});

test("the page has a title, a menu, a main area and a link to skip to it", () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise(() => {})),
  );
  render(<App />);
  expect(screen.getByRole("heading", { level: 1, name: strings.appName })).toBeTruthy();
  expect(screen.getByRole("main")).toBeTruthy();
  expect(screen.getByRole("link", { name: strings.skipToContent }).getAttribute("href")).toBe(
    "#content",
  );
  expect(screen.getByRole("link", { name: strings.navUpload }).getAttribute("href")).toBe(
    "#/upload",
  );
});

test("an unknown address says what to do next", () => {
  window.location.hash = "#/nope";
  render(<App />);
  expect(screen.getByText(strings.notFound)).toBeTruthy();
});

test("the upload address shows the form with its three file choices", () => {
  window.location.hash = "#/upload";
  render(<App />);
  expect(screen.getByRole("heading", { name: strings.uploadTitle })).toBeTruthy();
  expect(screen.getByLabelText(strings.fieldMain)).toBeTruthy();
  expect(screen.getByLabelText(strings.fieldCamera)).toBeTruthy();
  expect(screen.getByLabelText(strings.fieldScreen)).toBeTruthy();
});
