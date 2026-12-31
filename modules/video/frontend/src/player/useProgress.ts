// What this person has watched (FR-X-13): the ranges are saved every 15 seconds and on pause, and the
// lecture starts where they stopped. With progress switched off the route answers 404 and nothing is kept.
import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, getJson, putJson } from "../api";

const EVERY_MS = 15_000;
// Time updates come several times a second; a longer step was a jump, not watching.
const LARGEST_STEP_S = 3;
// A position this near the end starts from the beginning again.
const END_S = 5;

type Range = [number, number];

function add(ranges: Range[], [start, end]: Range): void {
  const last = ranges[ranges.length - 1];
  if (last && last[1] === start) last[1] = end;
  else ranges.push([start, end]);
}

/** `resume` is told once where this person stopped, when there is somewhere to go back to. */
export function useProgress(
  id: string,
  playing: boolean,
  duration: number,
  mode: string | null,
  resume: (seconds: number) => void,
) {
  const goTo = useRef(resume);
  useEffect(() => {
    goTo.current = resume;
  });
  const on = useRef(false);
  const [ended, setEnded] = useState(false);
  const unsent = useRef<Range[]>([]);
  const position = useRef(0);
  // Where playback was at the last update. A video starts at 0; every other start is a seek (`jumped`).
  const previous = useRef(0);
  const layout = useRef(mode);
  useEffect(() => {
    layout.current = mode;
  });

  useEffect(() => {
    let live = true;
    getJson<{ position_s?: number }>(`lessons/${id}/progress`)
      .then((found) => {
        if (!live) return;
        on.current = true;
        const at = found.position_s ?? 0;
        if (at > 0 && at < duration - END_S) goTo.current(at);
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [id, duration]);

  const save = useCallback(
    (leaving = false) => {
      if (!on.current || unsent.current.length === 0) return;
      const segments = unsent.current;
      unsent.current = [];
      const body = { segments, position_s: position.current, mode: layout.current };
      putJson(`lessons/${id}/progress`, body, leaving).catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 401) setEnded(true);
        // Kept for the next save; the server joins overlapping ranges.
        const later = unsent.current;
        unsent.current = segments;
        later.forEach((range) => add(unsent.current, range));
      });
    },
    [id],
  );

  useEffect(() => {
    if (!playing) return;
    const timer = window.setInterval(() => save(), EVERY_MS);
    const leave = () => save(true); // the tab is being closed or left
    window.addEventListener("pagehide", leave);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("pagehide", leave);
      save(); // paused, or the player is being closed
    };
  }, [playing, save]);

  return {
    /** A save was refused because the session is over. */
    ended,
    /** Playback has moved to `now`. */
    watched: (now: number) => {
      const from = previous.current;
      previous.current = now;
      position.current = now;
      if (now > from && now - from <= LARGEST_STEP_S) add(unsent.current, [from, now]);
    },
    /** A seek: what lies between was not watched. */
    jumped: (to: number) => {
      previous.current = to;
      position.current = to;
    },
  };
}
