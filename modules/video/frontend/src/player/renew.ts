// New media addresses before the old ones expire (FR-X-11, design 3.3). They are loaded in hidden
// video elements, which then take the place of the shown ones, so playback does not stop.
import { useEffect, useRef, useState } from "react";

import { ApiError, getJson } from "../api";
import type { PlayerData } from "../types";

const EARLY_MS = 60_000;
const SOONEST_MS = 5_000;
const RETRY_MS = 15_000;

export function useRenewal(id: string, first: PlayerData) {
  const [data, setData] = useState(first);
  const [next, setNext] = useState<PlayerData | null>(null);
  const [attempt, setAttempt] = useState(0);
  const ready = useRef(new Set<string>());
  const [ended, setEnded] = useState(false);
  // Whether new addresses were asked for, and the addresses whose time has run out.
  const [asked, setAsked] = useState(false);
  const [expired, setExpired] = useState<string | null>(null);
  const until = data.urls_expire_at;
  const isExpired = () => !!until && Date.now() >= Date.parse(until);

  useEffect(() => {
    if (!until) return;
    const timer = window.setTimeout(() => setExpired(until), Date.parse(until) - Date.now());
    return () => window.clearTimeout(timer);
  }, [until]);

  useEffect(() => {
    if (!data.urls_expire_at || next !== null) return;
    let live = true;
    const left = Date.parse(data.urls_expire_at) - Date.now() - EARLY_MS;
    const delay = attempt > 0 ? RETRY_MS : Math.max(left, SOONEST_MS);
    const timer = window.setTimeout(() => {
      setAsked(true);
      getJson<PlayerData>(`lessons/${id}/player`)
        .then((found) => {
          if (!live) return;
          ready.current.clear();
          setNext(found);
        })
        .catch((error: unknown) => {
          if (!live) return;
          if (error instanceof ApiError && error.status === 401) setEnded(true);
          setAttempt((n) => n + 1);
        });
    }, delay);
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [id, data, next, attempt]);

  return {
    data,
    next,
    ready,
    /** The session is over, so no new address will come. */
    ended,
    /** The addresses have run out and no new ones have arrived; it keeps asking. */
    lost: asked && !!until && expired === until,
    isExpired,
    /** The new addresses are loaded: use them. */
    take: () => {
      if (next === null) return;
      setData(next);
      setNext(null);
      setAttempt(0);
      setAsked(false);
    },
    /** A new address did not load: keep the old ones and ask again. */
    drop: () => {
      setNext(null);
      setAttempt((n) => n + 1);
    },
  };
}
