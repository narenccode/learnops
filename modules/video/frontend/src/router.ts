import { useEffect, useState } from "react";

export type Route =
  { page: "lessons" } | { page: "upload" } | { page: "lesson"; id: string } | { page: "missing" };

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/** The page a `#/...` address names. Anything else is "missing", never an error. */
export function parse(hash: string): Route {
  const path = hash.replace(/^#/, "").replace(/\/+$/, "");
  if (path === "" || path === "/lessons") return { page: "lessons" };
  if (path === "/upload") return { page: "upload" };
  const match = /^\/lessons\/(.+)$/.exec(path);
  if (match?.[1] !== undefined && UUID.test(match[1])) return { page: "lesson", id: match[1] };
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
