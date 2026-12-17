// Every user-facing string of the pages lives here (PRD UI-07; root CLAUDE.md section 6). Each says what
// happened and what to do next (UI-05).
export const strings = {
  appName: "LearnOps Studio",
  noScript: "This page needs JavaScript. Turn it on in your browser, then reload the page.",
  skipToContent: "Skip to the content",
  navPackages: "Packages",
  sessionEnded: "Your session has ended. Open Studio again from your Moodle course.",
  somethingWentWrong:
    "Something went wrong. Reload the page, and tell your administrator if it happens again.",
  loading: "Loading…",
  notFound: "That page does not exist. Go back to the list of packages.",

  packagesTitle: "Packages",
  packagesEmpty:
    "This course has no packages yet. Ask your administrator to import one, then reload the page.",
  columnPackage: "Package",
  columnVersion: "Version",
  columnSaved: "Saved",
  columnActions: "Actions",
  open: "Open",
  noVersion: "No version yet",
  versionNumber: "Version {number}",

  backToPackages: "Back to the packages",
  packageDetailsTitle: "Package {slug}",
  savedAt: "Saved {when}",
  download: "Download the zip",
  outlineSoon:
    "The outline and the item forms are not on this page yet. Download the zip to work on it outside Studio.",
} as const;

export function fill(text: string, values: Record<string, string | number>): string {
  return text.replace(/\{(\w+)\}/g, (_match, name: string) => String(values[name] ?? ""));
}

/** A moment as people read it, in UTC so that every reader sees the same text. */
export function when(iso: string): string {
  const moment = new Date(iso);
  if (Number.isNaN(moment.getTime())) return iso;
  return `${moment.toISOString().slice(0, 16).replace("T", " ")} UTC`;
}
