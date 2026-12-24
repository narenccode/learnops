import { strings } from "./strings";

// The page is served at <prefix>/app/ and the routes at <prefix>/api/, so the address is relative.
const API = "../api/";
const CSRF_HEADER = "X-LearnOps-CSRF";

export type Status = "queued" | "running" | "succeeded" | "failed";

export interface Counts {
  errors: number;
  warnings: number;
  not_checked: number;
}

export interface Item {
  section: number | null;
  idnumber: string | null;
  title: string | null;
}

export interface Finding {
  rule: string;
  severity: "error" | "warning";
  message: string;
  fix_hint: string | null;
  item: Item;
}

export interface Unchecked {
  rule: string;
  item: Item;
  reason: string;
}

export interface Run {
  id: string;
  name: string;
  status: Status;
  created_at: string;
  summary: Counts | null;
  results?: { findings?: Finding[]; not_checked?: Unchecked[]; error?: string } | null;
}

export interface Session {
  course: { id: string; title: string | null };
  csrf_token: string;
}

async function answerOf<T>(answer: Response): Promise<T> {
  if (answer.ok) return (await answer.json()) as T;
  let message = strings.somethingWentWrong;
  try {
    const body = (await answer.json()) as { message?: unknown };
    if (typeof body.message === "string") message = body.message;
  } catch {
    // Not our JSON (a proxy's page, say): keep the general message.
  }
  throw new Error(message);
}

export async function get<T>(path: string): Promise<T> {
  return answerOf<T>(await fetch(API + path, { credentials: "same-origin" }));
}

export async function upload(file: File, csrf: string): Promise<{ id: string }> {
  const form = new FormData();
  form.append("backup", file);
  const answer = await fetch(`${API}runs`, {
    method: "POST",
    credentials: "same-origin",
    headers: { [CSRF_HEADER]: csrf },
    body: form,
  });
  return answerOf<{ id: string }>(answer);
}
