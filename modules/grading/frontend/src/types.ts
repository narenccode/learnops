// The JSON the service answers (modules/grading/grading/web). Readers ignore fields they do not know.

export interface Session {
  role: string;
  course: { id: string; title: string | null };
  // The CSRF token every change sends in X-LearnOps-CSRF (SEC-09); the service adds it with the
  // decision pages. Without it the pages can show but not change anything.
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
}
