export interface Version {
  number: number;
  content_hash: string;
  created_at: string;
}

/** One activity of a week, as `GET /api/packages/{id}/outline` lists it (no body text). */
export interface ActivityOutline {
  type: string;
  idnumber: string;
  title: string;
  points: number | null;
}

export interface SectionOutline {
  number: number;
  title: string;
  idnumber: string | null;
  activities: ActivityOutline[];
}

export interface Outline {
  package_id: string;
  sections: SectionOutline[];
}

export interface Problem {
  code: string;
  message: string;
  fix_hint: string;
  row: number | null;
}

/** One activity as the learner would see it, from `GET /api/packages/{id}/preview/{section}`. `html` is already
 * cleaned by the service; `removed` names what the cleaning took out. */
export interface ActivityPreview {
  idnumber: string;
  type: string;
  title: string;
  html: string;
  problems: Problem[];
  removed: string[];
}

export interface Preview {
  package_id: string;
  section: { number: number; title: string };
  activities: ActivityPreview[];
}

/** One build, as the build routes show it (`state`: queued, running, generated or failed; `restore_state`:
 * pending until the harness reports passed or failed). */
export interface Build {
  id: string;
  package_id: string;
  version: number;
  mode: string;
  state: string;
  restore_state: string;
  messages: string[];
  restore_message: string | null;
  downloadable: boolean;
  created_at: string;
}

/** A page of a package's builds, newest first; `next_before` is null on the last page. */
export interface BuildList {
  builds: Build[];
  next_before: string | null;
}

/** A package as `GET /api/packages` and `GET /api/packages/{id}` show it (`current` is null before a first version). */
export interface Finding {
  message: string;
  fix_hint: string;
  idnumber?: string | null;
  severity?: string; // only the course rules give one
}

export interface ValidationOutcome {
  ok: boolean;
  errors: Finding[];
  not_checked: Finding[];
  rules_ran: boolean;
  findings: Finding[];
  rules_not_checked: Finding[];
}

/** The answer of `GET /api/packages/{id}/validation`. */
export interface Validation {
  version: number;
  state: "queued" | "running" | "done" | "failed";
  result: (Partial<ValidationOutcome> & { messages?: string[] }) | null;
}

export type ImportKind = "not_imported" | "protected" | "warning" | "problem";

/** The result of a finished import, in the answer of `GET /api/imports/{id}`. */
export interface Imported {
  package: { id: string; slug: string };
  ok: boolean;
  sections: number;
  activities: number;
  report: { kind: ImportKind; place: string; message: string }[];
}

/** The answer of `POST /api/imports` (202). */
export interface ImportQueued {
  id: string;
  state: "queued";
}

/** The answer of `GET /api/imports/{id}`. */
export interface ImportJob {
  id: string;
  state: "queued" | "running" | "done" | "failed";
  messages: string[];
  result: Imported | null;
}

export interface Package {
  id: string;
  slug: string;
  created_at: string;
  current: Version | null;
}

/** One activity's Markdown, from `GET /api/packages/{id}/activities/{idnumber}`. `version` is the number to send as
 * `base` when saving. */
export interface ActivityBody {
  package_id: string;
  version: number;
  idnumber: string;
  type: string;
  title: string;
  points: number | null;
  section: { number: number; title: string };
  has_body: boolean;
  body: string;
}

/** The answer of `POST /api/render`: the cleaned HTML of text that is not saved. */
export interface Rendered {
  html: string;
  problems: Problem[];
  removed: string[];
}

/** The answer of `PUT /api/packages/{id}/activities/{idnumber}?base=<n>`. */
export interface Saved {
  package_id: string;
  version: Version;
  changed: boolean;
}
