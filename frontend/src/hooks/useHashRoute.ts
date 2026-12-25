import { useCallback, useEffect, useState } from "react";

export type View = "dashboard" | "home" | "board" | "posts" | "finance" | "lab" | "legal" | "automations";
const VIEWS: readonly View[] = ["dashboard", "home", "board", "posts", "finance", "lab", "legal", "automations"];

export interface Route {
  view: View;
  /** «?» кейінгі параметрлер: мысалы, #/posts?post=<id> постты ашады. */
  params: URLSearchParams;
}

export function parse(hash: string): Route {
  const [path = "", query = ""] = hash.replace(/^#\/?/, "").split("?");
  const view = (VIEWS as readonly string[]).includes(path) ? (path as View) : "home";
  return { view, params: new URLSearchParams(query) };
}

/** Hash-роутер: #/board, #/posts, #/finance, #/legal, #/automations (+ ?параметрлер). */
export function useHashRoute(): [Route, (view: View, params?: Record<string, string>) => void] {
  const [route, setRoute] = useState<Route>(() => parse(window.location.hash));
  useEffect(() => {
    const onChange = () => setRoute(parse(window.location.hash));
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  const navigate = useCallback((next: View, params?: Record<string, string>) => {
    const query = params ? `?${new URLSearchParams(params).toString()}` : "";
    window.location.hash = `/${next}${query}`;
  }, []);
  return [route, navigate];
}

/** Jira карточкасынан домен терезесіндегі нәтижеге сілтеме. */
export function resultLink(url: string): { view: View; params: Record<string, string>; label: string } | null {
  const post = /\/posts\/([0-9a-f]{32})\.(?:png|jpg)$/.exec(url)?.[1];
  if (post) return { view: "posts", params: { post }, label: "Samal-да ашу" };
  const report = /\/reports\/([0-9a-f]{32})\.pdf$/.exec(url)?.[1];
  if (report) return { view: "finance", params: { report }, label: "Қаржыдан ашу" };
  if (/^\/(?:api|demo)\/documents\//.test(url)) return { view: "legal", params: {}, label: "Келісімшарттардан ашу" };
  return null;
}
