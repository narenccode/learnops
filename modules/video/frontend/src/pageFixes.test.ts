// @vitest-environment node
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

import { strings } from "./strings";

// Vitest does not process stylesheets, so the file is read as text.
const css = readFileSync("src/styles.css", "utf-8");

describe("page fixes", () => {
  it("does not tell a mentor that learners see the chapters", () => {
    // The embed snippet is a video with captions only; chapters stay on the mentor's lesson page.
    expect(strings.reviewApproved).toContain("video and captions");
    expect(strings.reviewApproved).not.toContain("captions and chapters");
  });

  it("keeps the words of the list's actions whole at phone width (UI-02)", () => {
    const rule = /table\.lessons \.actions a,\s*table\.lessons \.actions button\s*\{([^}]*)\}/.exec(
      css,
    );
    expect(rule?.[1]).toContain("white-space: nowrap");
    expect(rule?.[1]).toContain("overflow-wrap: normal");
  });
});
