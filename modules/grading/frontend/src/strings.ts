// Every text the pages show, in one place so it can be translated later (PRD UI-07). Messages say what
// happened and what to do next (UI-05). Texts from the service (its `message` and `hint`) are shown as
// they come: they live in modules/grading/grading/messages.py.
export const strings = {
  appName: "Grading assistant",
  noScript: "These pages need JavaScript. Turn it on in your browser, then open the page again.",
  skipToContent: "Skip to the content",
  navSubmissions: "Submissions",

  loading: "Loading…",
  somethingWentWrong:
    "Something went wrong and the page could not finish. Reload the page; if it happens again, tell the tool administrator.",
  sessionEnded:
    "Your session has ended or could not be read. Open the Grading activity in Moodle again to start a new session.",
  notFound: "There is no page at this address. Use the menu above to go back to the submissions.",

  submissionsTitle: "Submissions",
  submissionsIntro:
    "Every submission of this course that LearnOps has fetched, with its AI draft. Drafts are only suggestions: nothing reaches Moodle until you approve it.",
  submissionsEmpty:
    "No submissions yet. Fetch the course's submissions first (the status page comes in a later version; for now the tool administrator runs `python -m grading fetch`).",
  submissionsCount: (total: number, from: number, to: number) =>
    total === 0 ? "No submissions." : `Showing ${from} to ${to} of ${total} submissions.`,
  columnLearner: "Learner",
  columnAssignment: "Assignment",
  columnDraft: "Draft total",
  columnFlags: "Needs attention",
  columnState: "State",
  learnerLabel: (id: number) => `Moodle user ${id}`,
  noDraftTotal: "—",
  noDraftTotalLabel: "no total yet",
  flags: (flagged: number, unavailable: number) => {
    const parts: string[] = [];
    if (flagged > 0) parts.push(`${flagged} flagged`);
    if (unavailable > 0) parts.push(`${unavailable} unavailable`);
    return parts.length === 0 ? "none" : parts.join(", ");
  },

  pagination: "Pages of submissions",
  previousPage: "Previous page",
  nextPage: "Next page",
  pageOf: (page: number, pages: number) => `Page ${page} of ${pages}`,

  // The version states of design §5.4. An unknown state is shown by its name, never hidden.
  states: {
    fetched: "Fetched",
    checked: "Checked",
    drafted: "Drafted",
    in_review: "In review",
    approved: "Approved",
    write_queued: "Waiting to be written",
    written: "Written to Moodle",
    write_unknown: "Write not confirmed",
    conflict: "Changed in Moodle",
    refused: "Not written",
    stale: "Out of date",
  } as Record<string, string>,
  // The draft set of a version (grading.draft_set.status), when it is not usable.
  draftStatus: {
    unavailable: "Draft unavailable",
    discarded: "Draft discarded",
  } as Record<string, string>,
};
