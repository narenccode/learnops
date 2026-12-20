// The JSON the service answers (modules/grading/grading/web). Readers ignore fields they do not know.

export interface Session {
  role: string;
  course: { id: string; title: string | null };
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
