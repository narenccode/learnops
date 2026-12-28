import { useCallback, useEffect, useState } from "react";

import { ApiError } from "../api";
import { strings } from "../strings";

export type Loaded<T> =
  { status: "loading" } | { status: "failed"; message: string } | { status: "ready"; data: T };

/** Loads `load()` now and again whenever `refresh()` is called or `every` ms pass (when set). */
export function useLoad<T>(load: () => Promise<T>, every: (data: T) => number | null) {
  const [state, setState] = useState<Loaded<T>>({ status: "loading" });
  const [round, setRound] = useState(0);

  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    load()
      .then((data) => {
        if (!live) return;
        setState({ status: "ready", data });
        const wait = every(data);
        if (wait !== null) timer = setTimeout(() => setRound((n) => n + 1), wait);
      })
      .catch((error: unknown) => {
        if (!live) return;
        const message = error instanceof ApiError ? error.message : strings.somethingWentWrong;
        setState({ status: "failed", message });
      });
    return () => {
      live = false;
      clearTimeout(timer);
    };
    // `load` and `every` are fresh closures on every render; the page decides when to load again.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [round]);

  const refresh = useCallback(() => setRound((n) => n + 1), []);
  return [state, refresh] as const;
}
