import { strings } from "../strings";

const ENDINGS = [".mp4", ".mov", ".mkv", ".webm"];

export interface Picked {
  file?: File;
  error?: string;
}

/** The one video a person dropped or chose, or the words saying why it was not taken. The ending is only a first
 * check for the person's sake: the service checks the content itself (SEC-05). */
export function pickDropped(
  files: ArrayLike<File> | null | undefined,
  role: "main" | "camera" | "screen" = "main",
): Picked {
  if (!files || files.length === 0) return { error: strings.dropNone };
  if (files.length > 1) return { error: strings.dropOne };
  const file = files[0];
  if (file === undefined) return { error: strings.dropNone };
  const name = file.name.toLowerCase();
  // Camera and screen videos are listed with the lesson without being converted, so only an mp4 will do (FR-V-02).
  const endings = role === "main" ? ENDINGS : [".mp4"];
  if (endings.some((ending) => name.endsWith(ending))) return { file };
  return { error: role === "main" ? strings.dropKind : strings.dropKindMp4 };
}
