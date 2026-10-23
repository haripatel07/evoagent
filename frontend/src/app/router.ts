/**
 * Hash-based routing: deep links survive a browser refresh with no server
 * rewrite rules and no router dependency.
 */

export type Route =
  | { name: "demo" };

export function parseHash(hash: string): Route {
  const path = hash.replace(/^#/, "") || "/";
  const segments = path.split("/").filter(Boolean);
  if (segments.length === 0 || segments[0] !== "demo") return { name: "demo" };
  return { name: "demo" };
}

export function hrefFor(_route: Route): string {
  return "#/demo";
}

export function navigate(route: Route): void {
  window.location.hash = hrefFor(route).slice(1);
}