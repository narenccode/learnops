// The JSON the service answers (modules/grading/grading/web). Readers ignore fields they do not know.

export interface Session {
  role: string;
  course: { id: string; title: string | null };
  // The CSRF token every change sends in X-LearnOps-CSRF (SEC-09). Read as optional: without it (an
  // older service) the pages can show but not change anything.
  csrf_token?: string;
}

export interface SubmissionRow {
  version: string;
  assignment: string;
  learner: number;
  state: string;
  draft: string | null; // the latest draft set's status: ok, unavailable, discarded; null without one
  draft_total: number | null; // null until every criterion has a drafted score
  flagged: number;
  unavailable: number;
  // Similarity flags no mentor has acknowledged yet (FR-G-04). Optional: an older service leaves it out.
  similar?: number;
}

export interface SubmissionPage {
  page: number;
  page_size: number;
  total: number;
  submissions: SubmissionRow[];
}

export interface CheckResult {
  key: string; // "<criterion>.<check>"
  name: string;
  arg: string | null;
  result: string; // pass, fail, error
  reason: string | null;
  evidence: string | null;
  learner_originated: boolean; // the evidence holds text from the learner's work (design §9.5)
}

export interface EvidenceItem {
  kind: string; // check or excerpt
  id: string;
  quote?: string; // a verified quote from the learner's work
}

export interface Draft {
  score: number | null;
  status: string; // ok, flagged, unavailable
  flags: string[];
  evidence: EvidenceItem[];
  feedback: string;
}

export interface Decision {
  event: string; // sent back as based_on_event_id when the mentor decides again
  action: string; // approve, edit, reject, revoke
  score: number | null;
  feedback: string | null;
  at: string;
}

export interface Criterion {
  key: string;
  name: string;
  points: number;
  full_marks_when: string;
  judgement_only: boolean;
  draft: Draft | null;
  checks: CheckResult[];
  decision: Decision | null;
}

export interface Preview {
  total: number;
  points_total: number;
  text: string; // exactly the feedback comment the write would send (design §9.5)
}

export interface SubmissionDetail {
  version: string;
  assignment: string;
  learner: number;
  state: string;
  points_total: number | null;
  draft_set: {
    id: string;
    status: string;
    reason: string | null;
    prompt_version: string;
    created_at: string;
  } | null;
  criteria: Criterion[];
  // What the write would send, from each criterion's decision, or its draft before one; null until
  // every criterion has a score (and none is rejected). Added to the service with this page.
  preview?: Preview | null;
  // The version's similarity flags, either side of the pair, highest score first (FR-G-04).
  similarity?: SimilarityFlag[];
  // The latest write attempt, or null when none was made (review_route.py; design §10.1).
  write?: WriteAttempt | null;
}

// What Moodle did with the version's latest write. `retryable`: it ended refused or unknown (not
// because Moodle already holds the grade), and no retry is queued yet.
export interface WriteAttempt {
  attempt: string;
  status: string; // intent, written, unknown, conflict, refused, mismatch
  error_code: string | null;
  at: string;
  retryable: boolean;
}

// A similarity flag (review_route.py): an indicator for the mentor to look at, never a decision (C3.11).
export interface SimilarityFlag {
  flag: string;
  kind: string; // report or code
  score: number;
  threshold: number;
  other_version: string;
  other_learner: number;
  other_state: string;
  acknowledged_at: string | null;
}

// Where two flagged submissions match (matches_route.py): files and line ranges, never text or hashes.
// `available` is false when a stored fingerprint is gone: that is "could not look", not "no match".
export interface FlagMatches {
  flag: string;
  kind: string;
  available: boolean;
  truncated: boolean;
  sides: { version: string; files: { path: string; ranges: [number, number][] }[] }[];
}

// The status page (jobs_route.py): one job, never its payload, requester or lease owner.
export interface Job {
  job: string;
  type: string; // fetch, check, http_check, draft, similarity, write
  status: string; // queued, running, done, failed, cancelled
  version: string | null; // the submission it is about, if any
  attempts: number;
  max_attempts: number;
  run_after: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  error_code: string | null;
  worker_last_seen: string | null; // the last heartbeat of the worker running it
}

export interface JobList {
  jobs: Job[];
  more: boolean; // older jobs were left out
}

export interface FetchQueued {
  job: string;
  status: string;
  new: boolean; // false: a fetch of the course was already queued or running
}

// The confirmation page (assignment_route.py): the course's assignments as the last fetch saw them.
export interface CourseAssignment {
  cmid: number;
  name: string;
  status: string;
  max_grade: number;
  criteria: number | null; // the marking table's criteria, if the assignment has one
  seen_at: string;
  confirmed: { b1_idnumber: string; confirmed_at: string } | null;
}

export interface AssignmentList {
  assignments: CourseAssignment[];
}
