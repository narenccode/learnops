// Stopping at the moments of cues.json (FR-X-12).
import { useRef, useState } from "react";

import type { PlayerCue } from "../types";

const KNOWN = ["h5p", "image", "url"];
// Time updates come about four times a second, at up to twice the speed; a larger step is a jump.
const LARGEST_STEP_S = 2;

export function useCues(cues: PlayerCue[]) {
  const [open, setOpen] = useState<PlayerCue | null>(null);
  const last = useRef(-1);

  return {
    open,
    close: () => setOpen(null),
    /** After a seek: nothing that was jumped over is opened. */
    jumped: (to: number) => {
      last.current = to;
      setOpen(null);
    },
    /** The cue that playback has just reached, if any; it is now the open one. */
    reached: (now: number): PlayerCue | null => {
      const from = last.current;
      last.current = now;
      if (now - from > LARGEST_STEP_S) return null;
      const cue = cues.find((c) => KNOWN.includes(c.type) && c.t > from && c.t <= now) ?? null;
      if (cue) setOpen(cue);
      return cue;
    },
  };
}
