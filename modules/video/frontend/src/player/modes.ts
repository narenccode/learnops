// The six layouts of a two-track lesson (FR-X-03) and the one remembered for each course, in this
// browser only (design section 5: stored on the server only once progress is built).
export const MODES = ["dual", "side", "pip", "pipSwapped", "camera", "slides"] as const;
export type Mode = (typeof MODES)[number];

const key = (course: string) => `learnops-video.layout.${course}`;

export function rememberedMode(course: string): Mode {
  if (course === "") return "dual";
  try {
    const stored = window.localStorage.getItem(key(course));
    return MODES.find((mode) => mode === stored) ?? "dual";
  } catch {
    return "dual"; // storage can be switched off; the player still works
  }
}

export function rememberMode(course: string, mode: Mode): void {
  if (course === "") return;
  try {
    window.localStorage.setItem(key(course), mode);
  } catch {
    // storage can be full or switched off; only the memory of the choice is lost
  }
}
