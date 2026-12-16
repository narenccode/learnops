import { strings } from "../strings";

const ENDINGS = [".mp4", ".mov", ".mkv", ".webm"];

export interface Picked {
  file?: File;
  error?: string;
}

/** The one video a person dropped or chose, or the words saying why it was not taken. The ending is only a first
 * check for the person's sake: the service checks the content itself (SEC-05). */
export function pickDropped(files: ArrayLike<File> | null | undefined): Picked {
  if (!files || files.length === 0) return { error: strings.dropNone };
  if (files.length > 1) return { error: strings.dropOne };
  const file = files[0];
  if (file === undefined) return { error: strings.dropNone };
  const name = file.name.toLowerCase();
  return ENDINGS.some((ending) => name.endsWith(ending)) ? { file } : { error: strings.dropKind };
}
