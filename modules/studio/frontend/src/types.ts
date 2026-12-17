export interface Version {
  number: number;
  content_hash: string;
  created_at: string;
}

/** A package as `GET /api/packages` and `GET /api/packages/{id}` show it (`current` is null before a first version). */
export interface Package {
  id: string;
  slug: string;
  created_at: string;
  current: Version | null;
}
