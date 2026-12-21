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
  packagesEmpty: "This course has no packages yet. Upload a package zip to make the first one.",
  uploadTitle: "Upload a package",
  uploadHelp:
    "Give the package a short name with lowercase letters, digits and single hyphens, for example intro-course.",
  uploadName: "Package name",
  uploadFile: "Package zip file",
  uploadButton: "Upload",
  uploading: "Uploading…",
  uploadMissing: "Type a package name and choose a zip file, then choose Upload.",
  importTitle: "Import a Moodle backup",
  importHelp:
    "Makes a new package from a .mbz file. Without a name, the course's short name is used.",
  importName: "Name for the imported package (optional)",
  importFile: "Moodle backup file (.mbz)",
  importButton: "Import",
  importing: "Sending the backup…",
  importQueued: "Waiting to be read. This page updates by itself.",
  importRunning:
    "Reading the backup. A large one can take a few minutes. This page updates by itself.",
  importMissing: "Choose a .mbz file, then choose Import.",
  importDone: "Made the package {name}: {sections} sections, {activities} activities.",
  importHasProblems: "Fix the problems listed below before you build this package.",
  importItem: "{kind}: {place}: {message}",
  importKindNotImported: "Not imported",
  importKindProtected: "Protected item, left out",
  importKindWarning: "Check this",
  importKindProblem: "Problem",
  importOpen: "Open the imported package",

  columnPackage: "Package",
  columnVersion: "Version",
  columnSaved: "Saved",
  columnActions: "Actions",
  open: "Open",
  noVersion: "No version yet",
  versionNumber: "Version {number}",

  pageWeek: "Preview",
  pageActivity: "Edit activity",
  pageMissing: "Page not found",

  backToPackages: "Back to the packages",
  packageDetailsTitle: "Package {slug}",
  savedAt: "Saved {when}",
  download: "Download the zip",
  openOutline: "Open the outline",
  outlineSoon:
    "Open the outline and choose Edit on an activity to change its text. Or download the zip to work on it outside Studio.",

  checkTitle: "Check of this version",
  checkWaiting: "This version is waiting to be checked. The result appears here.",
  checkFailed: "This version could not be checked.",
  checkPassed: "No errors were found by the checks that ran.",
  checkFound: "Problems found: {count}.",
  checkWholePackage: "The whole package",
  checkError: "Error",
  checkWarning: "Warning",
  checkItem: "{severity}: {message} {hint}",
  checkRulesNotRun: "The course rules did not run. Fix the errors above, then save again.",
  checkNotChecked: "Not checked ({count})",

  openBuilds: "Open the builds",
  buildsTitle: "Builds",
  buildsHelp:
    "A build is a Moodle backup (.mbz) of the newest saved version. Restore it into a test course before you use it.",
  buildNow: "Build",
  buildsEmpty: "Nothing has been built yet. Choose Build to make the first backup.",
  buildHeading: "Version {number}, asked {when}",
  buildQueued: "Waiting to be built. This page updates by itself.",
  buildRunning: "Being built. This page updates by itself.",
  buildUntested: "Built, not yet restore-tested. Restore it into a test course first.",
  buildPassed: "Built, and it passed the restore test.",
  buildRestoreFailed:
    "It failed the restore test, so it cannot be downloaded. Fix the package and build again. {message}",
  buildFailed: "The build failed. Fix what is listed here, save, and build again.",
  buildDownload: "Download version {number}",
  buildsOlder: "Show older builds",

  outlineTitle: "Outline",
  backToPackage: "Back to the package",
  outlineEmpty: "This package has no weeks yet. Download the zip and add them outside Studio.",
  weekHeading: "Section {number}: {title}",
  weekEmpty: "This section has no activities.",
  activityKind: "{type}, {id}",
  activityPoints: "{points} points",
  moveUp: "Move {title} up",
  moveDown: "Move {title} down",
  moveButtonUp: "Up",
  moveButtonDown: "Down",
  moved: "Moved {title} to place {place} of {total}.",
  previewWeek: "Preview section {number}",
  backToOutline: "Back to the outline",
  previewTitle: "Section {number}: {title}, as a learner sees it",
  previewApprox:
    "This is an approximate view: Moodle may draw a page a little differently. It shows the stored version, not changes you have not saved.",
  previewEmpty: "This section has no activities to show.",
  previewNoBody: "This activity has no text yet.",
  previewFrameTitle: "Preview of {title}",
  problemsHeading: "Things to fix in {title}",
  problemRow: "Row {row}: {message} {hint}",
  problemPlain: "{message} {hint}",
  removedNote: "These parts are not allowed and are left out of the preview: {names}.",
  orderNotSaved:
    "You changed the order here. It is not saved yet: saving comes later, so this order is lost when you leave the page.",
  resetOrder: "Put the activities back in their first order",
  editActivity: "Edit {title}",
  editButton: "Edit",
  itemTitle: "Edit {title}",
  itemWhere: "Section {number}: {title}, {type}, {id}",
  itemTextLabel: "Text of the activity (Markdown)",
  itemTextHelp:
    "Write in Markdown. Choose Preview to see how a learner will see it. Nothing is saved until you choose Save.",
  tabsLabel: "Write or preview",
  tabWrite: "Write",
  tabPreview: "Preview",
  save: "Save",
  saving: "Saving…",
  savedVersion: "Saved as version {number}. Later saves build on it.",
  savedSame: "Nothing changed, so no new version was made.",
  leaveAsk:
    "You have changes that are not saved. If you leave this page they are lost. Choose OK to leave, or Cancel to stay and save.",
  unsaved: "You have changes that are not saved. Choose Save before you leave this page.",
  tooLong:
    "The text is longer than {limit} KB, so it cannot be saved. Shorten it or split it into two pages.",
  noBody:
    "This activity has no text file in the package, so there is nothing to edit here. Download the zip and add one outside Studio.",
  conflictReload:
    "Reload the page to see the newest text. Your changes here are kept until you reload, so copy them first.",
  reload: "Reload the page",
  previewing: "Making the preview…",
  previewUnsaved:
    "This preview shows the text you wrote, saved or not. Choose Write to keep editing.",
  protectedNote: "This activity cannot be changed in Studio.",
  orderReset: "The activities are back in their first order.",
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
