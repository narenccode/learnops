import { useEffect, useState } from "react";

export type Route = { page: "submissions"; number: number } | { page: "missing" };

/** The page a `#/...` address names. Anything else is "missing", never an error. */
export function parse(hash: string): Route {
  const path = hash.replace(/^#/, "").replace(/\/+$/, "");
  if (path === "" || path === "/submissions") return { page: "submissions", number: 1 };
  const match = /^\/submissions\/page\/([1-9][0-9]{0,5})$/.exec(path);
  if (match?.[1] !== undefined) return { page: "submissions", number: Number(match[1]) };
  return { page: "missing" };
}

export function pageHref(number: number): string {
  return number === 1 ? "#/submissions" : `#/submissions/page/${number}`;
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
