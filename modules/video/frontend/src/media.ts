import type { LessonDetail } from "./types";

/** The address of a file of the lesson: media_base_url + "/" + folder + "/" + a relative path (C-08).
 * The tool stores no address. Returns null when the media server's address or the folder is not known. */
export function mediaUrl(
  lesson: Pick<LessonDetail, "folder" | "media_base_url">,
  path: string,
): string | null {
  const base = lesson.media_base_url ?? "";
  const folder = lesson.folder ?? "";
  if (base === "" || folder === "") return null;
  // A relative path only: nothing that climbs out of the lesson folder or names another site.
  if (path.startsWith("/") || path.includes("..") || path.includes(":")) return null;
  return `${base.replace(/\/+$/, "")}/${folder}/${path}`;
}
