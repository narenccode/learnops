import { describe, expect, it } from "vitest";

import { fillHtml } from "./htmlStrings";
import { strings } from "./strings";

describe("fillHtml", () => {
  it("fills the page title from the strings file", () => {
    expect(fillHtml("<title>{{appName}}</title>")).toBe(`<title>${strings.appName}</title>`);
  });

  it("refuses a placeholder that is not a text", () => {
    expect(() => fillHtml("{{states}}")).toThrow(/not a text/);
    expect(() => fillHtml("{{nothing}}")).toThrow(/not a text/);
  });
});
