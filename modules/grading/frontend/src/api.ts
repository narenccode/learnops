import { strings } from "./strings";
import type { Session } from "./types";

// The pages are served at <prefix>/app/ and the service's routes at <prefix>/api/, so "../api/" reaches
// them whatever prefix the gateway or proxy puts in front (the pages use relative links throughout).
export const API = "../api/";
export const CSRF_HEADER = "X-LearnOps-CSRF";

/** A refusal from the service: its `{code, message, hint}` (design §6.1), or this page's own sentence. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly hint: string;

  constructor(status: number, code: string, message: string, hint = "") {
    super(message);
    this.status = status;
    this.code = code;
    this.hint = hint;
  }
}

async function refusal(answer: Response): Promise<ApiError> {
  try {
    const body = (await answer.json()) as { code?: unknown; message?: unknown; hint?: unknown };
    if (typeof body.message === "string" && body.message !== "") {
      return new ApiError(
        answer.status,
        typeof body.code === "string" ? body.code : "error",
        body.message,
        typeof body.hint === "string" ? body.hint : "",
      );
    }
  } catch {
    // Not the service's JSON (for example a proxy's error page): fall through to our own sentence.
  }
  const ended = answer.status === 401;
  return new ApiError(
    answer.status,
    ended ? "session" : "error",
    ended ? strings.sessionEnded : strings.somethingWentWrong,
  );
}

export async function getJson<T>(path: string): Promise<T> {
  let answer: Response;
  try {
    answer = await fetch(API + path, { credentials: "same-origin" });
  } catch {
    throw new ApiError(0, "unreachable", strings.somethingWentWrong);
  }
  if (!answer.ok) throw await refusal(answer);
  return (await answer.json()) as T;
}

let session: Promise<Session> | null = null;

/** The launch's session, read once and shared; a failed read is tried again next time. */
export function readSession(): Promise<Session> {
  session ??= getJson<Session>("session").catch((error: unknown) => {
    session = null;
    throw error;
  });
  return session;
}

/** Forget the session, so the next read asks the service again (tests; a new launch). */
export function forgetSession(): void {
  session = null;
}

/** A change: POST with the session's CSRF token (SEC-09). The answer's body is returned as JSON. */
export async function postJson<T>(path: string, body?: unknown): Promise<T> {
  const token = (await readSession()).csrf_token;
  if (token === undefined || token === "") {
    throw new ApiError(0, "no_csrf_token", strings.cannotChange);
  }
  let answer: Response;
  try {
    answer = await fetch(API + path, {
      method: "POST",
      credentials: "same-origin",
      headers: {
        [CSRF_HEADER]: token,
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "unreachable", strings.changeNotSent);
  }
  if (!answer.ok) throw await refusal(answer);
  return (await answer.json()) as T;
}
