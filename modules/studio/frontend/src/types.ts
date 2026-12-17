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

/** A package as `GET /api/packages` and `GET /api/packages/{id}` show it (`current` is null before a first version). */
export interface Package {
  id: string;
  slug: string;
  created_at: string;
  current: Version | null;
}
