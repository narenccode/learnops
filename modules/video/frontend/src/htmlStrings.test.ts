import { expect, test } from "vitest";

import indexHtml from "../index.html?raw";
import { fillHtml } from "./htmlStrings";
import { strings } from "./strings";

const page = (): Document => new DOMParser().parseFromString(fillHtml(indexHtml), "text/html");

test("the document title comes from the strings file", () => {
  expect(page().title).toBe(strings.appName);
});

test("a page without JavaScript says what to do, without the React bundle", () => {
  const noscript = page().querySelector("noscript");
  expect(noscript).not.toBeNull();
  // happy-dom keeps the content of <noscript> as text, so read it as text.
  expect(noscript?.textContent).toContain(strings.noScript);
  // The message is in the HTML itself, outside the element React fills.
  expect(
    page()
      .querySelector("#root")
      ?.contains(noscript ?? null),
  ).toBe(false);
});

test("no placeholder is left in the page", () => {
  expect(fillHtml(indexHtml)).not.toContain("{{");
});

test("a placeholder is replaced by its string and an unknown one is an error", () => {
  expect(fillHtml("<p>{{appName}}</p>")).toBe(`<p>${strings.appName}</p>`);
  expect(() => fillHtml("<p>{{nothing}}</p>")).toThrow("nothing");
});
