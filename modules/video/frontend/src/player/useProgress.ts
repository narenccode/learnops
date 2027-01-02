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

// Shared by the tabs of this browser, so a later save in any of them has a higher number. Only a number.
const ORDER_KEY = "learnops-video.order";

/** Higher than `floor`, than what any tab here has used, and than the time of an earlier save. */
function nextOrder(floor: number): number {
  let shared = 0;
  try {
    shared = Number(window.localStorage.getItem(ORDER_KEY)) || 0;
  } catch {
    // storage switched off: the clock and this tab's own count still apply
  }
  const next = Math.max(floor + 1, shared + 1, Date.now() * 1000);
  try {
    window.localStorage.setItem(ORDER_KEY, String(next));
  } catch {
    // as above
  }
  return next;
}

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
  // Whether progress is kept: not known until the first read is answered, then on or off (404).
  const kept = useRef<"unknown" | "on" | "off">("unknown");
  // A save asked for before that: sent when the answer says progress is on, dropped when off.
  const waitingForRead = useRef(false);
  const [ended, setEnded] = useState(false);
  const unsent = useRef<Range[]>([]);
  const position = useRef(0);
  // The position the server holds as far as this page knows, so a seek alone is still worth saving.
  const sentPosition = useRef(0);
  const sentMode = useRef(mode);
  // True after a save that lost was sent again, so that it is not sent for ever.
  const retried = useRef(false);
  // One save is on its way at a time: the server keeps the last position it receives, so two on the
  // way could arrive in the wrong order. A save asked for meanwhile goes out when the answer is in.
  const inFlight = useRef(false);
  const again = useRef(false);
  // Each save carries a higher number than the one before (see `nextOrder`). The server keeps the
  // position of the highest, so a save arriving late cannot move it back, also when the one sent as
  // the tab is left overlaps an earlier one. It starts from the stored number, for a slow clock.
  const last = useRef(0);
  // A random name for this page, to settle two tabs that counted the same at the same moment.
  const writer = useRef("");
  useEffect(() => {
    const random = crypto.getRandomValues(new Uint32Array(2));
    writer.current = Array.from(random, (n) => n.toString(36)).join("-");
  }, []);
  // What the unanswered save carried: a tab closing then sends it again, or it could be lost.
  const pending = useRef<Range[]>([]);
  // Where playback was at the last update. A video starts at 0; every other start is a seek (`jumped`).
  const previous = useRef(0);
  const layout = useRef(mode);
  useEffect(() => {
    layout.current = mode;
  });

  const save = useCallback(
    function save(leaving = false): void {
      if (kept.current === "off") return;
      const unanswered = leaving && inFlight.current;
      const clean =
        unsent.current.length === 0 &&
        position.current === sentPosition.current &&
        layout.current === sentMode.current;
      if (clean && !unanswered) return;
      // The first read is not answered yet: wait for it, but a page being left cannot, so it
      // sends at once and the server refuses it when progress is off.
      if (kept.current === "unknown" && !leaving) {
        waitingForRead.current = true;
        return;
      }
      // A page being left cannot wait for the answer; the one before it was sent earlier.
      if (inFlight.current && !leaving) {
        again.current = true;
        return;
      }
      // Sent twice does no harm: the server joins the ranges.
      const segments = unanswered ? [...pending.current, ...unsent.current] : unsent.current;
      unsent.current = [];
      pending.current = segments;
      last.current = nextOrder(last.current);
      const body = {
        segments,
        position_s: position.current,
        mode: layout.current,
        order: last.current,
        writer: writer.current,
      };
      sentPosition.current = position.current;
      sentMode.current = layout.current;
      inFlight.current = true;
      putJson<{ order?: number; position_s?: number; mode?: string | null }>(
        `lessons/${id}/progress`,
        body,
        leaving,
      )
        .then((stored) => {
          // Higher than ours when another device saved with a faster clock: go on from it.
          last.current = Math.max(last.current, stored.order ?? 0);
          // Another position or layout than the one sent: this save lost, to a tie between tabs or to a
          // device with a faster clock. Send what this page has now once more, with a higher order.
          // A save without a layout leaves the stored one, so only a layout that was sent counts.
          const lost =
            (stored.position_s !== undefined && stored.position_s !== body.position_s) ||
            (body.mode !== null && stored.mode !== undefined && stored.mode !== body.mode);
          if (lost && !retried.current) {
            sentPosition.current = -1;
            again.current = true;
          }
          retried.current = lost && !retried.current;
        })
        .catch((error: unknown) => {
          if (error instanceof ApiError && error.status === 401) setEnded(true);
          // Kept for the next save; the server joins overlapping ranges.
          const later = unsent.current;
          unsent.current = segments;
          later.forEach((range) => add(unsent.current, range));
          sentPosition.current = -1;
        })
        .finally(() => {
          inFlight.current = false;
          if (again.current) {
            again.current = false;
            save();
          }
        });
    },
    [id],
  );

  useEffect(() => {
    let live = true;
    getJson<{ position_s?: number; order?: number }>(`lessons/${id}/progress`)
      .then((found) => {
        if (!live) return;
        kept.current = "on";
        last.current = Math.max(last.current, found.order ?? 0);
        const at = found.position_s ?? 0;
        sentPosition.current = at;
        if (at > 0 && at < duration - END_S) goTo.current(at);
        if (waitingForRead.current) {
          waitingForRead.current = false;
          save();
        }
      })
      .catch((error: unknown) => {
        if (!live) return;
        // Only a 404 means "switched off"; another failure may pass, and a save is tried then.
        const off = error instanceof ApiError && error.status === 404;
        kept.current = off ? "off" : "on";
        if (waitingForRead.current) {
          waitingForRead.current = false;
          if (!off) save();
        }
      });
    return () => {
      live = false;
    };
  }, [id, duration, save]);

  useEffect(() => {
    if (!playing) return;
    const timer = window.setInterval(() => save(), EVERY_MS);
    return () => {
      window.clearInterval(timer);
      save(); // paused, or the player is being closed
    };
  }, [playing, save]);

  // Whether or not it is playing: a seek made while paused is still worth keeping.
  useEffect(() => {
    const leave = () => save(true); // the tab is being closed or left
    window.addEventListener("pagehide", leave);
    return () => window.removeEventListener("pagehide", leave);
  }, [save]);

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
