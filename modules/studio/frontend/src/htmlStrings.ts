import { strings } from "./strings";

// index.html holds `{{name}}` placeholders so the page title and the message for a browser without
// JavaScript come from the same strings file as every other text (PRD UI-07). The message has to be in the
// HTML itself: without JavaScript the React bundle never runs.
export function fillHtml(html: string): string {
  return html.replace(/\{\{(\w+)\}\}/g, (_match, name: string) => {
    // Only plain text strings: a group of strings (such as the state names) is not a placeholder.
    const value: unknown = Object.hasOwn(strings, name)
      ? (strings as Record<string, unknown>)[name]
      : undefined;
    if (typeof value !== "string") {
      throw new Error(`index.html uses {{${name}}}, which is not a text in src/strings.ts`);
    }
    return escapeHtml(value);
  });
}

function escapeHtml(text: string): string {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}
