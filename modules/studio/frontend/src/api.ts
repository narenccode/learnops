import { strings } from "./strings";

// The pages are served at <prefix>/app/, and the service's routes are at <prefix>/, so "../" reaches them
// whatever prefix the gateway or proxy puts in front (the pages use relative links throughout).
export const API = "../";
// The session's CSRF token (SEC-09) comes from the same service, under the same prefix: relative, never "/lti/..."
// from the site's root, which would drop a path prefix a gateway or proxy puts in front.
export const SESSION_URL = `${API}lti/session`;
export const CSRF_HEADER = "X-LearnOps-CSRF";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export interface Session {
  csrf: string;
  role: string;
}

let session: Promise<Session> | null = null;

/** The session's CSRF token and role, read once. A failed read is tried again next time. */
export function readSession(): Promise<Session> {
  session ??= fetch(SESSION_URL, { credentials: "same-origin" })
    .then(async (answer) => {
      if (!answer.ok) throw new ApiError(answer.status, "session", strings.sessionEnded);
      const body = (await answer.json()) as { csrf_token?: unknown; launch?: { role?: unknown } };
      if (typeof body.csrf_token !== "string") {
        throw new ApiError(answer.status, "session", strings.sessionEnded);
      }
      const role = typeof body.launch?.role === "string" ? body.launch.role : "";
      return { csrf: body.csrf_token, role };
    })
    .catch((error: unknown) => {
      session = null;
      throw error;
    });
  return session;
}

/** The CSRF token of this session. */
export async function csrfToken(): Promise<string> {
  return (await readSession()).csrf;
}

export function forgetToken(): void {
  session = null;
}

async function refusal(answer: Response): Promise<ApiError> {
  try {
    const body = (await answer.json()) as { error?: unknown; message?: unknown };
    const message = typeof body.message === "string" ? body.message : strings.somethingWentWrong;
    return new ApiError(
      answer.status,
      typeof body.error === "string" ? body.error : "error",
      message,
    );
  } catch {
    return new ApiError(answer.status, "error", strings.somethingWentWrong);
  }
}

export async function getJson<T>(path: string): Promise<T> {
  const answer = await fetch(API + path, { credentials: "same-origin" });
  if (!answer.ok) throw await refusal(answer);
  return (await answer.json()) as T;
}

export async function postJson<T>(path: string, body?: unknown): Promise<T> {
  return send<T>("POST", path, body);
}

/** Saves Markdown as the plain-text body of a PUT. The browser adds Content-Length for a string body (the service
 * refuses a chunked one), and Origin by itself; the CSRF token is added here. */
export async function putText<T>(path: string, text: string): Promise<T> {
  const answer = await fetch(API + path, {
    method: "PUT",
    credentials: "same-origin",
    headers: { [CSRF_HEADER]: await csrfToken(), "Content-Type": "text/plain; charset=utf-8" },
    body: text,
  });
  if (!answer.ok) throw await refusal(answer);
  return (await answer.json()) as T;
}

/** Sends a file as the whole body of a POST. The browser adds Content-Length for a file (the service refuses a
 * chunked body), and Origin by itself; the CSRF token is added here. */
export async function postFile<T>(path: string, file: Blob, type: string): Promise<T> {
  const answer = await fetch(API + path, {
    method: "POST",
    credentials: "same-origin",
    headers: { [CSRF_HEADER]: await csrfToken(), "Content-Type": type },
    body: file,
  });
  if (!answer.ok) throw await refusal(answer);
  return (await answer.json()) as T;
}

export async function patchJson<T>(path: string, body: unknown): Promise<T> {
  return send<T>("PATCH", path, body);
}

async function send<T>(method: string, path: string, body?: unknown): Promise<T> {
  const answer = await fetch(API + path, {
    method,
    credentials: "same-origin",
    headers: {
      [CSRF_HEADER]: await csrfToken(),
      ...(body === undefined ? {} : { "Content-Type": "application/json" }),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!answer.ok) throw await refusal(answer);
  return (await answer.json()) as T;
}
