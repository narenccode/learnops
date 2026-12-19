import { strings } from "./strings";
import type { Session } from "./types";

// The pages are served at <prefix>/app/ and the service's routes at <prefix>/api/, so "../api/" reaches
// them whatever prefix the gateway or proxy puts in front (the pages use relative links throughout).
export const API = "../api/";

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

export function readSession(): Promise<Session> {
  return getJson<Session>("session");
}
