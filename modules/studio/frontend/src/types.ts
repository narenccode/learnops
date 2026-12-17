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

/** A package as `GET /api/packages` and `GET /api/packages/{id}` show it (`current` is null before a first version). */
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
