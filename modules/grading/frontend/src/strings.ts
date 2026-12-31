// Every text the pages show, in one place so it can be translated later (PRD UI-07). Messages say what
// happened and what to do next (UI-05). Texts from the service (its `message` and `hint`) are shown as
// they come: they live in modules/grading/grading/messages.py.
// What a job's reason means and what to do next (UI-05). A code with no sentence is shown alone.
const jobErrorReasons: Record<string, string> = {
  budget_exceeded: "The AI budget is used up. Grade this by hand, or ask your administrator.",
  spend_unreconciled:
    "An earlier AI call has an unknown cost that is not checked yet. Ask your administrator to check it and to put this job back in the queue.",
  cost_ceiling_unknown: "The AI prices are not set, so nothing was sent. Ask your administrator.",
  model_log_unavailable:
    "The AI call record could not be read or written, so nothing was used. Try again later.",
  model_unavailable: "The AI service is not available. Try again later or grade by hand.",
};

export const strings = {
  appName: "Grading assistant",
  noScript: "These pages need JavaScript. Turn it on in your browser, then open the page again.",
  skipToContent: "Skip to the content",
  navSubmissions: "Submissions",
  navJobs: "Status",

  loading: "Loading…",
  somethingWentWrong:
    "Something went wrong and the page could not finish. Reload the page; if it happens again, tell the tool administrator.",
  sessionEnded:
    "Your session has ended or could not be read. Open the Grading activity in Moodle again to start a new session.",
  notFound: "There is no page at this address. Use the menu above to go back to the submissions.",

  submissionsTitle: "Submissions",
  submissionsIntro:
    "Every submission of this course that LearnOps has fetched, with its AI draft. Drafts are only suggestions: nothing reaches Moodle until you approve it.",
  submissionsEmpty: "No submissions yet. Fetch the course's submissions first, on the Status page.",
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
  flags: (flagged: number, unavailable: number, similar = 0) => {
    const parts: string[] = [];
    if (flagged > 0) parts.push(`${flagged} flagged`);
    if (unavailable > 0) parts.push(`${unavailable} unavailable`);
    if (similar > 0) parts.push(`${similar} similar to another`);
    return parts.length === 0 ? "none" : parts.join(", ");
  },

  pagination: "Pages of submissions",
  previousPage: "Previous page",
  nextPage: "Next page",
  pageOf: (page: number, pages: number) => `Page ${page} of ${pages}`,

  openSubmission: (id: number) => `Open the submission of Moodle user ${id}`,

  // The detail page (design §6.1, PRD C3.4).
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

  // Decisions (FR-G-05, FR-G-07; design §6.1). Each one is recorded with who made it and what changed.
  cannotChange:
    "This page cannot save changes: the session did not give it a security token. Open the Grading activity in Moodle again.",
  changeNotSent:
    "Your change could not be sent: the service did not answer. Check your connection and try again; nothing was saved.",
  approve: "Approve",
  approveLabel: (name: string) => `Approve the draft for ${name}`,
  edit: "Edit",
  editLabel: (name: string) => `Edit the score and feedback for ${name}`,
  reject: "Reject",
  rejectLabel: (name: string) => `Reject the draft for ${name}`,
  revoke: "Withdraw approval",
  revokeLabel: (name: string) => `Withdraw your approval of ${name}`,
  saving: "Saving…",
  decisionSaved: (name: string) => `Saved your decision for ${name}.`,
  pastReview:
    "This submission is past review (queued, written or out of date), so its decisions can no longer change here.",
  editTitle: (name: string) => `Your score and feedback for ${name}`,
  editScore: (points: number) => `Score (0 to ${points})`,
  editFeedback: "Feedback for the learner",
  editSave: "Save and approve",
  editCancel: "Cancel",
  scoreMissing: "Enter a score.",
  scoreOutOfRange: (points: number) => `The score must be a number from 0 to ${points}.`,
  feedbackMissing: "Write the feedback the learner will read.",
  feedbackTooLong: (most: number) =>
    `The feedback is too long: shorten it to at most ${most.toLocaleString("en")} characters.`,
  approveAll: "Approve all criteria as drafted",
  approveAllHint:
    "Every criterion has a ready draft and none is decided yet, so you can approve them all at once.",
  approveAllDone: "Approved every criterion as drafted.",
  bulkTitle: "Approve unchanged drafts",
  bulkIntro:
    "Approve every submission whose drafts are all ready and not yet decided, exactly as drafted. Submissions with a flagged or missing draft are left for you to decide one by one.",
  bulkStart: "Approve unchanged drafts…",
  bulkConfirm: "Yes, approve them",
  bulkCancel: "Cancel",
  bulkConfirmText:
    "Approve every submission whose drafts are all ready and undecided? Each approval is recorded with your name. Nothing is written to Moodle until you queue the write.",
  bulkDone: (approved: number, left: number) =>
    `Approved ${approved} submission${approved === 1 ? "" : "s"}; ${left} left for you to decide one by one.`,
  bulkSimilar: (n: number) =>
    `${n} of them ${n === 1 ? "has" : "have"} a similarity flag nobody has looked at yet: open ${n === 1 ? "it" : "them"} and acknowledge the flag first.`,

  // Asking for the approved grades to be written (FR-G-06; design §6.1, §10.1). Nothing is released.
  writeBulkTitle: "Write approved grades to Moodle",
  writeBulkIntro:
    "Send the grades and feedback you have approved to Moodle. They arrive as ready for release: nothing is released, and learners see nothing until you release them in Moodle.",
  writeBulkStart: "Write approved grades to Moodle…",
  writeBulkConfirm: "Yes, write them",
  writeBulkCancel: "Cancel",
  writeBulkConfirmText:
    "Write every approved grade of this course to Moodle now? Only submissions where you approved or edited every criterion are sent, as ready for release. Learners see nothing until you release the grades in Moodle, and submissions you have not finished reviewing are left alone.",
  writeBulkNext:
    "Open the Status page to follow them: each grade appears in Moodle as ready for release when its write finishes.",
  writeBulkDone: (queued: number, waiting: number, already: number) =>
    `Queued ${queued} grade${queued === 1 ? "" : "s"} for writing.` +
    (waiting > 0
      ? ` ${waiting} still wait${waiting === 1 ? "s" : ""} for you to finish reviewing.`
      : "") +
    (already > 0 ? ` ${already} ${already === 1 ? "was" : "were"} already queued or written.` : ""),
  writeBulkNone: (waiting: number) =>
    waiting > 0
      ? `Nothing was queued: no submission has every criterion approved yet. ${waiting} still wait${waiting === 1 ? "s" : ""} for you to finish reviewing.`
      : "Nothing was queued: no submission has every criterion approved yet.",
  writeBulkRefusals: (refused: Record<string, number>) =>
    `Not queued: ${Object.entries(refused)
      .map(([code, n]) => `${n} ${code}`)
      .join(", ")}. Open those submissions and check them in Moodle.`,

  // Similarity flags (FR-G-04; PRD C3.11): a prompt to look, never a plagiarism decision.
  writeTitle: "Writing to Moodle",
  writeStatuses: {
    intent: "A write was started and has not finished.",
    written: "The grade and the feedback were written to Moodle and read back.",
    unknown:
      "It is not known whether Moodle received the last write. Nothing is sent again unless you ask.",
    mismatch: "Moodle holds different values from the ones sent. Check this learner in Moodle.",
    conflict: "The learner's work or grade changed in Moodle. Check this learner in Moodle.",
    refused: "The last write was refused, so nothing was changed in Moodle.",
  } as Record<string, string>,
  writeCode: (code: string) => `Reason: ${code}`,
  writeAt: (at: string) => `Last attempt ${at}`,
  writeQueued: "A new write is waiting to run. Reload this page in a minute.",
  writeConfirmed:
    "Moodle already holds the values that were sent. Open the learner in Moodle's grading screen and confirm them there.",
  writeRetryStart: "Send this grade again",
  writeRetryText:
    "Send the approved marks to Moodle again? Every check runs again first, and nothing is released to the learner.",
  writeRetryConfirm: "Yes, send it again",
  writeRetryDone: "The grade is queued to be sent again. Reload this page to see what Moodle did.",
  similarityTitle: "Similar to another submission",
  similarityIntro:
    "LearnOps found this work close to another learner's. This is only a prompt to look: it is not a plagiarism decision, and it changes no score. Compare the two, then mark the flag as looked at.",
  similarityKinds: { report: "Report text", code: "Code" } as Record<string, string>,
  similarityScore: (score: number, threshold: number) =>
    `${Math.round(score * 100)}% alike (flagged from ${Math.round(threshold * 100)}%)`,
  similarityOther: (learner: number) => `Compare with Moodle user ${learner}`,
  similarityAcknowledged: (at: string) => `Looked at ${at}`,
  similarityAcknowledge: "I've looked at this",
  similarityAcknowledgeLabel: (learner: number) =>
    `Mark the similarity with Moodle user ${learner} as looked at`,
  similarityDone: "Marked as looked at. The flag stays shown; nothing else changed.",
  similarityShowWhere: "Show where",
  similarityHideWhere: "Hide",
  similarityShowWhereLabel: (learner: number) =>
    `Show the files and lines that match Moodle user ${learner}`,
  similarityLoading: "Loading the matching lines…",
  similarityThisSide: "This submission",
  similarityOtherSide: (learner: number) => `Moodle user ${learner}`,
  similarityNoLines: "No matching lines are listed for this side.",
  similarityReportFile: "Report text",
  similarityLines: (from: number, to: number) =>
    from === to ? `line ${from}` : `lines ${from}\u2013${to}`,
  similarityMore:
    "More matches exist than are listed here, or a long file name was cut. Compare the two submissions in full.",
  similarityUnavailable:
    "The stored fingerprints of this pair are no longer available, so the matching lines cannot be shown. This does not mean nothing matches.",

  // The assignment confirmation page (FR-G-01; design §4.1, §6.1; guide, #186).
  navAssignments: "Assignments",
  assignmentsTitle: "Assignments",
  assignmentsIntro:
    "Moodle does not tell LearnOps which planned assignment (B1) each Moodle assignment is. Confirm it once for each one you want graded: until then its submissions are not fetched.",
  assignmentsEmpty:
    "No assignments yet. Fetch the course's submissions first, on the Status page; the list comes from that fetch.",
  // What the last fetch found (grading/fetch.py AssignmentStatus): only "to_grade" can be graded.
  assignmentStatuses: {
    to_grade: "Ready to grade",
    team_submission: "Team submissions: not graded here",
    not_points: "Not graded in points: not graded here",
    no_grade: "No grade set in Moodle",
    description_hidden: "Description hidden from learners: not graded here",
    workflow_off: "Marking workflow is off in Moodle: turn it on to grade here",
    description_not_html: "Description is not HTML: the marking table cannot be read",
    table_missing: "No marking table in the description",
    table_invalid: "The marking table could not be read",
    grade_scale_mismatch: "The marking table's points differ from the maximum grade",
  } as Record<string, string>,
  assignmentMaxGrade: (points: number) => `Out of ${points}`,
  assignmentCriteria: (n: number | null) =>
    n === null ? "No marking table" : `${n} criteri${n === 1 ? "on" : "a"}`,
  assignmentSeen: (at: string) => `Last seen by a fetch ${at}`,
  assignmentConfirmed: (idnumber: string, at: string) => `Confirmed as ${idnumber} (${at})`,
  assignmentNotConfirmed: "Not confirmed: not graded yet",
  assignmentIdLabel: (name: string) => `B1 assignment id for ${name}`,
  assignmentIdHint:
    "The id from the course plan, for example demo-project: lower-case letters and digits, joined by single hyphens.",
  assignmentIdBad:
    "That is not a B1 assignment id. Use lower-case letters and digits separated by single hyphens, at most 100 characters.",
  assignmentConfirmStart: "Confirm…",
  assignmentConfirmText: (name: string, idnumber: string) =>
    `Confirm that "${name}" is the B1 assignment ${idnumber}? This is done once: only an administrator can undo it.`,
  assignmentConfirm: "Yes, confirm",
  assignmentCancel: "Cancel",
  assignmentDone: (name: string, idnumber: string) =>
    `Confirmed: "${name}" is ${idnumber}. Its submissions are fetched from the next fetch.`,

  // The status page (PRD UI-04; design §6.1): the course's jobs, which can be left and come back to.
  jobsTitle: "Status",
  jobsIntro:
    "The work LearnOps is doing for this course, newest first. You can leave this page: the work goes on, and the list shows where it is when you come back.",
  fetchStart: "Fetch submissions from Moodle",
  fetchHint:
    "Reads the course's submissions from Moodle. Nothing is written to Moodle, and the learners see nothing.",
  fetchQueued: "The fetch is queued. It appears in the list below.",
  fetchAlready: "A fetch of this course is already waiting or running; it is shown below.",
  refresh: "Refresh",
  jobsEmpty: "Nothing has run for this course yet. Start with a fetch.",
  jobsMore: "Only the newest jobs are shown.",
  columnJob: "Job",
  columnJobStatus: "Status",
  columnAttempts: "Attempts",
  columnStarted: "Started",
  columnWorker: "Worker last seen",
  columnJobAction: "Action",
  attemptsOf: (attempts: number, most: number) => `${attempts} of ${most}`,
  notYet: "not yet",
  noWorker: "—",
  cancel: "Cancel",
  cancelLabel: (type: string, when: string) => `Cancel the ${type} job queued on ${when}`,
  cancelled: "The job is cancelled.",
  openJobSubmission: "Open the submission",
  jobTypes: {
    fetch: "Fetch from Moodle",
    check: "Automatic checks",
    http_check: "Demo link check",
    draft: "AI draft",
    similarity: "Similarity check",
    write: "Write to Moodle",
  } as Record<string, string>,
  jobStatuses: {
    queued: "Waiting",
    running: "Running",
    done: "Done",
    failed: "Failed",
    cancelled: "Cancelled",
  } as Record<string, string>,
  jobErrorReasons,
  jobErrorCode: (code: string) =>
    jobErrorReasons[code] === undefined
      ? `Reason: ${code}`
      : `Reason: ${code}. ${jobErrorReasons[code]}`,

  // The version states of design §5.4. An unknown state is shown by its name, never hidden.
  states: {
    fetched: "Fetched",
    checked: "Checked",
    drafted: "Drafted",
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
