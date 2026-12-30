// Stopping at the moments of cues.json (FR-X-12). The player's own seeking goes through `seek`, so a
// time update that moved far on is playback that arrived late: it goes back to the first cue it passed.
import { useEffect, useRef, useState } from "react";

import { getJson } from "../api";
import type { PlayerCue } from "../types";

const KNOWN = ["h5p", "image", "url"];
// A seek to the exact moment of a cue opens it when playback starts from there.
const BEFORE_S = 0.001;

export function useCues(id: string, all: PlayerCue[]) {
  const cues = all.filter((c) => KNOWN.includes(c.type)).sort((a, b) => a.t - b.t);
  // The cues reached and not yet left, in order. Positions in `cues`, so new addresses are picked up.
  const [queue, setQueue] = useState<number[]>([]);
  const done = useRef(new Set<number>());
  const last = useRef(-1);
  // Quizzes finished in an earlier visit, when answers are recorded; otherwise the route is absent.
  const [before, setBefore] = useState<readonly string[]>([]);
  useEffect(() => {
    let live = true;
    getJson<{ answered?: string[] }>(`lessons/${id}/answers`)
      .then((found) => live && setBefore(found.answered ?? []))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [id]);
  const finished = (c: PlayerCue) => c.type === "h5p" && before.includes(c.ref);
  const must = (c: PlayerCue) => c.required && !finished(c);

  const where = (wanted: (c: PlayerCue, i: number) => boolean) =>
    cues.flatMap((c, i) => (wanted(c, i) ? [i] : []));
  const index = queue[0];
  const open = index === undefined ? null : (cues[index] ?? null);

  return {
    open,
    /** The open cue must be done before going on. */
    required: open !== null && must(open),
    /** Tells two cues at the same moment apart. */
    key: index,
    /** A required cue is waiting, the open one or one after it. */
    blocked: queue.some((i) => cues[i] !== undefined && must(cues[i])),
    /** The open cue is done; true when another one waits at this moment. */
    next: (): boolean => {
      if (index !== undefined) done.current.add(index);
      setQueue(queue.slice(1));
      return queue.length > 1;
    },
    clear: () => setQueue([]),
    /** The position to go to: a required cue that is not done cannot be passed (B6.2). `stopped`
     * means such a cue is now open, also when it is exactly where the viewer asked to go. */
    seek: (to: number): { at: number; stopped: boolean } => {
      const stop = cues.find((c, i) => must(c) && !done.current.has(i) && c.t <= to);
      const at = stop ? stop.t : to;
      last.current = stop ? at : at - BEFORE_S;
      setQueue(stop ? where((c, i) => c.t === at && !done.current.has(i)) : []);
      return { at, stopped: stop !== undefined };
    },
    /** The moment of the first cue playback has just reached, now open; null when there is none.
     * Cues after it are reached again as playback goes on from there. */
    reached: (now: number): number | null => {
      const from = last.current;
      const first = cues.find((c) => c.t > from && c.t <= now);
      last.current = first ? first.t : now;
      if (!first) return null;
      setQueue(where((c) => c.t === first.t));
      return first.t;
    },
  };
}
