// A small client for the tus 1.0.0 protocol (creation, HEAD, PATCH): resumable uploads in chunks (FR-V-01).
// Written here because the usual npm client pulls in a package with no licence on the registry (PRD C-11).
import { CSRF_HEADER, csrfToken } from "./api";
import { strings } from "./strings";

export const CHUNK_BYTES = 90 * 1024 * 1024; // below a 100 MB proxy limit (FR-V-01)
const TUS = { "Tus-Resumable": "1.0.0" };
const RETRIES = 3;

export class TusError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export interface TusOptions {
  endpoint: string;
  file: Blob & { name: string; lastModified: number };
  metadata: Record<string, string>;
  chunkBytes?: number;
  onProgress: (sent: number, total: number) => void;
  fetchFn?: typeof fetch;
  store?: Pick<Storage, "getItem" | "setItem" | "removeItem">;
  sleep?: (ms: number) => Promise<void>;
  signal?: AbortSignal;
}

function encode(value: string): string {
  const bytes = new TextEncoder().encode(value);
  return btoa(Array.from(bytes, (b) => String.fromCharCode(b)).join(""));
}

export function metadataHeader(metadata: Record<string, string>): string {
  return Object.entries(metadata)
    .map(([key, value]) => `${key} ${encode(value)}`)
    .join(",");
}

/** The key under which a started upload's address is kept, so a reload can pick it up again. */
export function fingerprint(file: TusOptions["file"], metadata: Record<string, string>): string {
  const place = `${metadata.lesson ?? ""}:${metadata.role ?? ""}`;
  return `learnops-tus:${place}:${file.name}:${file.size}:${file.lastModified}`;
}

async function failure(answer: Response): Promise<TusError> {
  try {
    const body = (await answer.json()) as { message?: unknown };
    if (typeof body.message === "string") return new TusError(answer.status, body.message);
  } catch {
    // not our JSON: fall through to the general message
  }
  return new TusError(answer.status, strings.uploadFailed);
}

/** The offset the server reports: present, a whole number, and not beyond the file. Anything else is an error,
 * never a guess (a missing header must not read as 0, nor a wrong number as "done"). */
function offsetOf(answer: Response, size: number): number {
  const text = answer.headers.get("Upload-Offset");
  const at = text !== null && /^\d+$/.test(text) ? Number(text) : Number.NaN;
  if (!Number.isSafeInteger(at) || at > size)
    throw new TusError(answer.status, strings.uploadOffsetBad);
  return at;
}

const wait = (ms: number): Promise<void> => new Promise((done) => setTimeout(done, ms));

export async function upload(options: TusOptions): Promise<void> {
  const { endpoint, file, metadata, onProgress, signal } = options;
  const http = options.fetchFn ?? fetch;
  const store = options.store ?? localStorage;
  const sleep = options.sleep ?? wait;
  const chunk = options.chunkBytes ?? CHUNK_BYTES;
  const key = fingerprint(file, metadata);
  const csrf = await csrfToken();
  const changing = { ...TUS, [CSRF_HEADER]: csrf };

  // One try, no repeat. Creation (POST) and sending a part (PATCH) are not repeated blindly: if the answer was
  // lost the server may already have acted, so a repeat could make a second upload or send a stale offset.
  const once = (url: string, init: RequestInit): Promise<Response> =>
    http(url, { ...init, credentials: "same-origin", signal });

  // HEAD only reads, so it is safe to repeat after a dropped network.
  const head = async (url: string): Promise<Response> => {
    let last: unknown;
    for (let attempt = 0; attempt <= RETRIES; attempt += 1) {
      try {
        return await once(url, { method: "HEAD", headers: TUS });
      } catch (error) {
        if (signal?.aborted) throw error;
        last = error;
        await sleep(500 * 2 ** attempt);
      }
    }
    throw last instanceof Error ? last : new TusError(0, strings.uploadFailed);
  };

  // After a lost answer to a PATCH, ask the server how much it has and carry on from there.
  const serverOffset = async (url: string): Promise<number> => {
    const known = await head(url);
    if (!known.ok) throw await failure(known);
    return offsetOf(known, file.size);
  };

  let url = store.getItem(key);
  let offset = 0;
  if (url !== null) {
    const known = await head(url);
    if (known.ok) {
      offset = offsetOf(known, file.size); // a bad answer stops here and keeps the saved address
    } else if (known.status === 404 || known.status === 410) {
      store.removeItem(key); // the server says it is gone (expired or stopped): start a new upload
      url = null;
    } else {
      // A server error or a refusal does not show that the upload is gone: keep the saved address, say what
      // happened, and let the person try again later (the next try resumes).
      throw await failure(known);
    }
  }
  if (url === null) {
    let created: Response;
    try {
      created = await once(endpoint, {
        method: "POST",
        headers: {
          ...changing,
          "Upload-Length": String(file.size),
          "Upload-Metadata": metadataHeader(metadata),
        },
      });
    } catch (error) {
      if (signal?.aborted) throw error;
      // The answer was lost, so we do not know whether an upload was made: do not make another by itself.
      throw new TusError(0, strings.uploadFailed);
    }
    const where = created.headers.get("Location");
    if (created.status !== 201 || where === null) throw await failure(created);
    url = new URL(where, new URL(endpoint, window.location.href)).toString();
    store.setItem(key, url);
  }

  onProgress(offset, file.size);
  let lost = 0;
  while (offset < file.size) {
    const end = Math.min(offset + chunk, file.size);
    let sent: Response;
    try {
      sent = await once(url, {
        method: "PATCH",
        headers: {
          ...changing,
          "Content-Type": "application/offset+octet-stream",
          "Upload-Offset": String(offset),
        },
        body: file.slice(offset, end),
      });
    } catch (error) {
      if (signal?.aborted || lost >= RETRIES) throw error;
      lost += 1;
      await sleep(500 * 2 ** lost);
      offset = await serverOffset(url); // the part may or may not have arrived: ask, do not guess
      onProgress(offset, file.size);
      continue;
    }
    if (sent.status !== 204) throw await failure(sent);
    lost = 0;
    offset = offsetOf(sent, file.size);
    onProgress(offset, file.size);
  }
  store.removeItem(key);
}
