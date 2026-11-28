import { useEffect, useState } from "react";

export type Route = {
  section: string;
  id: string;
};

export function parseHash(hash: string): Route {
  const clean = hash.replace(/^#\/?/, "");
  const [section = "", id = ""] = clean.split("/");
  return { section: section || "experiences", id };
}

export function navigate(hash: string, replace = false) {
  const target = hash.startsWith("#") ? hash : `#${hash}`;
  if (replace) {
    window.history.replaceState(null, "", target);
  } else {
    window.location.hash = target;
  }
}

export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(() => parseHash(window.location.hash));
  useEffect(() => {
    const onHash = () => setRoute(parseHash(window.location.hash));
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  return route;
}
