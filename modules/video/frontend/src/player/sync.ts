// Keeping the second video with the first (FR-X-04, design 3.2). Stricter than the PRD's 150 ms, to
// leave room for the alignment error already in the files.
export const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2];
export const CHECK_MS = 250;
const NUDGE_OVER_S = 0.06;
const SEEK_OVER_S = 0.1;
const NUDGE = 0.05;

/** What to set on the follower: its speed, and a time to move it to when it is too far off. */
export function correction(
  master: number,
  follower: number,
  speed: number,
): { rate: number; time?: number } {
  const drift = master - follower;
  if (Math.abs(drift) > SEEK_OVER_S) return { rate: speed, time: master };
  if (Math.abs(drift) <= NUDGE_OVER_S) return { rate: speed };
  return { rate: speed * (1 + Math.sign(drift) * NUDGE) };
}
