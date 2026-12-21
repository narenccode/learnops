import { cleanup, render, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { App } from "../App";
import { strings } from "../strings";

afterEach(() => {
  cleanup();
  window.location.hash = "";
  vi.unstubAllGlobals();
});

const id = "0b6f3f0e-4b1a-4c43-9d6e-2f6c2f0a9b11";

test("each page names itself in the tab title, and the title follows the address", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise<Response>(() => {})),
  );
  render(<App />);
  expect(document.title).toBe(`${strings.packagesTitle}, ${strings.appName}`);
  for (const [hash, name] of [
    [`#/packages/${id}/builds`, strings.buildsTitle],
    [`#/packages/${id}/outline`, strings.outlineTitle],
    ["#/nowhere", strings.pageMissing],
  ]) {
    window.location.hash = hash ?? "";
    await waitFor(() => expect(document.title).toBe(`${name}, ${strings.appName}`));
  }
});
