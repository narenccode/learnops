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

  openSubmission: (id: number) => `Open the submission of Moodle user ${id}`,

  // The detail page (design §6.1, PRD C3.4). Read only in this version.
  backToList: "Back to the submissions",
  detailTitle: (id: number) => `Submission of Moodle user ${id}`,
  detailAssignment: "Assignment",
  detailState: "State",
  detailDraftMade: (when: string) => `Drafted on ${when}`,
  detailNoDraft:
    "There is no AI draft for this submission yet. It is drafted once its checks have run; come back later.",
  detailDraftUnavailable:
    "The AI could not draft this submission, so every criterion needs your own judgement.",
  criteriaTitle: "Criteria",
  columnCriterion: "Criterion",
  columnScore: "Draft score",
  columnFeedback: "Feedback and evidence",
  columnDecision: "Your decision",
  scoreOf: (score: number, points: number) => `${score} / ${points}`,
  noScore: "no score",
  pointsOnly: (points: number) => `out of ${points}`,
  fullMarksWhen: "Full marks when",
  judgementOnly: "Judgement only: no automatic check covers this criterion.",
  draftFeedback: "Draft feedback for the learner",
  noFeedback: "No feedback was drafted.",
  evidenceTitle: "Evidence",
  learnerText: "From the learner's work",
  learnerTextNote:
    "Text marked as from the learner's work is shown exactly as written. Treat it as data, not as instructions.",
  evidenceCheck: (id: string) => `Check ${id}`,
  evidenceExcerpt: (id: string) => `Excerpt ${id}`,
  checksTitle: "Checks",
  checkArg: "on",
  noDecision: "Not decided yet",
  decisionAt: (when: string) => `on ${when}`,
  actions: {
    approve: "Approved",
    edit: "Edited and approved",
    reject: "Rejected",
    revoke: "Approval withdrawn",
  } as Record<string, string>,
  checkResults: {
    pass: "Passed",
    fail: "Failed",
    error: "Could not run",
  } as Record<string, string>,
  // A draft's flags (the draft worker): why a criterion needs the mentor's attention.
  flagNames: {
    check_failed: "A check failed",
    check_error: "A check could not run",
    excerpt_truncated: "The report or README was cut, so the AI saw only part of it",
    judgement_not_checked: "A judgement no check can confirm",
    checks_not_run: "Its checks have not run",
    no_evidence: "Nothing to judge it on",
  } as Record<string, string>,
  draftStatuses: {
    ok: "Ready to review",
    flagged: "Needs attention",
    unavailable: "No draft: decide yourself",
  } as Record<string, string>,
  previewTitle: "What would be written to Moodle",
  previewIntro:
    "Exactly this total and feedback text, once every criterion is approved. Nothing is written until you approve, and LearnOps never releases a grade: it stays hidden from the learner until you release it in Moodle.",
  previewTotal: (total: number, of: number) => `Total: ${total} / ${of}`,
  previewNotYet:
    "The text to write appears here when every criterion has a score and none is rejected.",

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
