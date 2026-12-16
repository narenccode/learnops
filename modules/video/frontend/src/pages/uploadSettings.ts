import { getJson } from "../api";
import { strings } from "../strings";

/** The part size the service is set to (FR-V-01: configurable, so a part stays under the proxy's limit). It is read
 * before every upload rather than written into the page, so changing `UPLOAD_CHUNK_MB` needs no new build. An answer
 * that is not a whole positive number stops the upload, because guessing a size could break the proxy limit. */
export async function loadChunkBytes(): Promise<number> {
  const settings = await getJson<{ chunk_bytes?: unknown }>("upload-settings");
  const size = settings.chunk_bytes;
  if (typeof size !== "number" || !Number.isSafeInteger(size) || size <= 0) {
    throw new Error(strings.uploadSettingsBad);
  }
  return size;
}
