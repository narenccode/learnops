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

  const send = async (url: string, init: RequestInit): Promise<Response> => {
    let last: unknown;
    for (let attempt = 0; attempt <= RETRIES; attempt += 1) {
      try {
        return await http(url, { ...init, credentials: "same-origin", signal });
      } catch (error) {
        if (signal?.aborted) throw error;
        last = error;
        await sleep(500 * 2 ** attempt); // the network dropped: wait, then try the same request again
      }
    }
    throw last instanceof Error ? last : new TusError(0, strings.uploadFailed);
  };

  let url = store.getItem(key);
  let offset = 0;
  if (url !== null) {
    const known = await send(url, { method: "HEAD", headers: TUS });
    if (known.ok) {
      offset = Number(known.headers.get("Upload-Offset") ?? "0");
    } else {
      store.removeItem(key); // another session, or the upload was stopped: start again
      url = null;
    }
  }
  if (url === null) {
    const created = await send(endpoint, {
      method: "POST",
      headers: {
        ...changing,
        "Upload-Length": String(file.size),
        "Upload-Metadata": metadataHeader(metadata),
      },
    });
    const where = created.headers.get("Location");
    if (created.status !== 201 || where === null) throw await failure(created);
    url = new URL(where, new URL(endpoint, window.location.href)).toString();
    store.setItem(key, url);
  }

  onProgress(offset, file.size);
  while (offset < file.size) {
    const end = Math.min(offset + chunk, file.size);
    const sent = await send(url, {
      method: "PATCH",
      headers: {
        ...changing,
        "Content-Type": "application/offset+octet-stream",
        "Upload-Offset": String(offset),
      },
      body: file.slice(offset, end),
    });
    if (sent.status !== 204) throw await failure(sent);
    offset = Number(sent.headers.get("Upload-Offset") ?? end);
    onProgress(offset, file.size);
  }
  store.removeItem(key);
}
