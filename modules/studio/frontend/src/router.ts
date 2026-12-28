import { useEffect, useState } from "react";

export type Route =
  | { page: "packages" }
  | { page: "package"; id: string }
  | { page: "outline"; id: string }
  | { page: "builds"; id: string }
  | { page: "week"; id: string; week: number }
  | { page: "activity"; id: string; idnumber: string }
  | { page: "missing" };

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/** An idnumber as the address holds it (percent-encoded); null when it is not readable or not sensible. The service
 * decides whether the activity exists: this only keeps control characters and huge values out of the address. */
function decodeIdnumber(part: string): string | null {
  try {
    const value = decodeURIComponent(part);
    // eslint-disable-next-line no-control-regex
    return value.length > 0 && value.length <= 100 && !/[\u0000-\u001f\u007f]/.test(value)
      ? value
      : null;
  } catch {
    return null;
  }
}

/** The page a `#/...` address names. Anything else is "missing", never an error. */
export function parse(hash: string): Route {
  const path = hash.replace(/^#/, "").replace(/\/+$/, "");
  if (path === "" || path === "/packages") return { page: "packages" };
  const week = /^\/packages\/([^/]+)\/weeks\/([1-9]\d{0,5})$/.exec(path);
  if (week?.[1] !== undefined && week[2] !== undefined && UUID.test(week[1])) {
    return { page: "week", id: week[1], week: Number(week[2]) };
  }
  const item = /^\/packages\/([^/]+)\/activities\/([^/]+)$/.exec(path);
  if (item?.[1] !== undefined && item[2] !== undefined && UUID.test(item[1])) {
    const idnumber = decodeIdnumber(item[2]);
    return idnumber === null ? { page: "missing" } : { page: "activity", id: item[1], idnumber };
  }
  const match = /^\/packages\/([^/]+)(\/outline|\/builds)?$/.exec(path);
  if (match?.[1] !== undefined && UUID.test(match[1])) {
    const page =
      match[2] === "/outline" ? "outline" : match[2] === "/builds" ? "builds" : "package";
    return { page, id: match[1] };
  }
  return { page: "missing" };
}

// A page with work that is not saved can ask before the address changes inside Studio (a link, the header, the
// browser's Back button). `beforeunload` cannot: it only fires when the browser leaves the whole page.
let leaving: (() => boolean) | null = null;

/** Sets (or, with null, removes) the question asked before the address changes; it returns true to go on. */
export function askBeforeLeaving(ask: (() => boolean) | null): void {
  leaving = ask;
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parse(window.location.hash));
  useEffect(() => {
    let shown = window.location.hash;
    const change = () => {
      const next = window.location.hash;
      if (next === shown) return; // the address put back after a "stay" arrives here too
      if (leaving !== null && !leaving()) {
        window.location.hash = shown;
        return;
      }
      shown = next;
      setRoute(parse(next));
    };
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  return route;
}
