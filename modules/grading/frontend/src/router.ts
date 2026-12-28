import { useEffect, useState } from "react";

export type Route =
  | { page: "submissions"; number: number }
  | { page: "submission"; version: string }
  | { page: "jobs" }
  | { page: "assignments" }
  | { page: "missing" };

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/** The page a `#/...` address names. Anything else is "missing", never an error. */
export function parse(hash: string): Route {
  const path = hash.replace(/^#/, "").replace(/\/+$/, "");
  if (path === "" || path === "/submissions") return { page: "submissions", number: 1 };
  if (path === "/jobs") return { page: "jobs" };
  if (path === "/assignments") return { page: "assignments" };
  const match = /^\/submissions\/page\/([1-9][0-9]{0,5})$/.exec(path);
  if (match?.[1] !== undefined) return { page: "submissions", number: Number(match[1]) };
  const one = /^\/submissions\/(.+)$/.exec(path);
  if (one?.[1] !== undefined && UUID.test(one[1])) return { page: "submission", version: one[1] };
  return { page: "missing" };
}

export function pageHref(number: number): string {
  return number === 1 ? "#/submissions" : `#/submissions/page/${number}`;
}

export const JOBS_HREF = "#/jobs";
export const ASSIGNMENTS_HREF = "#/assignments";

export function submissionHref(version: string): string {
  return `#/submissions/${version}`;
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
