import { useEffect, useState } from "react";

export type Route =
  | { page: "packages" }
  | { page: "package"; id: string }
  | { page: "outline"; id: string }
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
  const match = /^\/packages\/([^/]+)(\/outline)?$/.exec(path);
  if (match?.[1] !== undefined && UUID.test(match[1])) {
    return match[2] === undefined
      ? { page: "package", id: match[1] }
      : { page: "outline", id: match[1] };
  }
  return { page: "missing" };
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parse(window.location.hash));
  useEffect(() => {
    const change = () => setRoute(parse(window.location.hash));
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  return route;
}
