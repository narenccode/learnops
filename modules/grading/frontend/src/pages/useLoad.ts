import { useEffect, useState } from "react";

import { ApiError } from "../api";
import { strings } from "../strings";

export type Loaded<T> =
  | { status: "loading" }
  | { status: "failed"; message: string; hint: string }
  | { status: "ready"; data: T };

/** Loads `load()` now and again whenever one of `keys` changes. A result is kept with the keys it was
 * loaded for, so a page that changed shows "loading" at once instead of the previous page's rows.
 * A change of `refresh` loads again but keeps showing the current result until the new one arrives,
 * so the page (and the keyboard focus in it) stays put after a decision. */
export function useLoad<T>(
  load: () => Promise<T>,
  keys: readonly unknown[],
  refresh = 0,
): Loaded<T> {
  const key = JSON.stringify(keys);
  const [result, setResult] = useState<{ key: string; loaded: Loaded<T> } | null>(null);

  useEffect(() => {
    let live = true;
    load()
      .then((data) => {
        if (live) setResult({ key, loaded: { status: "ready", data } });
      })
      .catch((error: unknown) => {
        if (!live) return;
        const loaded: Loaded<T> =
          error instanceof ApiError
            ? { status: "failed", message: error.message, hint: error.hint }
            : { status: "failed", message: strings.somethingWentWrong, hint: "" };
        setResult({ key, loaded });
      });
    return () => {
      live = false;
    };
    // `load` is a fresh closure on every render; `key` names what makes the page load again.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, refresh]);

  return result !== null && result.key === key ? result.loaded : { status: "loading" };
}
