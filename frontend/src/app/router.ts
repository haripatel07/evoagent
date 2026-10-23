/**
 * Hash-based routing: deep links survive a browser refresh with no server
 * rewrite rules and no router dependency.
 */

export type Route =
  | { name: "router" }
  | { name: "demo" }
  | { name: "overview" }
  | { name: "experiments" }
  | { name: "experiment"; id: string }
  | { name: "case-study" }
  | { name: "questions" }
  | { name: "compare" }
  | { name: "evidence" }
  | { name: "system" };

export function parseHash(hash: string): Route {
  const path = hash.replace(/^#/, "") || "/";
  const segments = path.split("/").filter(Boolean);
  if (segments.length === 0) return { name: "router" };
  switch (segments[0]) {
    case "router":
      return { name: "router" };
    case "demo":
      return { name: "demo" };
    case "overview":
      return { name: "overview" };
    case "experiments":
      return segments.length > 1
        ? { name: "experiment", id: decodeURIComponent(segments[1]) }
        : { name: "experiments" };
    case "case-study":
      return { name: "case-study" };
    case "questions":
      return { name: "questions" };
    case "compare":
      return { name: "compare" };
    case "evidence":
      return { name: "evidence" };
    case "system":
      return { name: "system" };
    default:
      return { name: "router" };
  }
}

export function hrefFor(route: Route): string {
  switch (route.name) {
    case "router":
      return "#/";
    case "demo":
      return "#/demo";
    case "overview":
      return "#/overview";
    case "experiments":
      return "#/experiments";
    case "experiment":
      return `#/experiments/${encodeURIComponent(route.id)}`;
    case "case-study":
      return "#/case-study";
    case "questions":
      return "#/questions";
    case "compare":
      return "#/compare";
    case "evidence":
      return "#/evidence";
    case "system":
      return "#/system";
  }
}

export function navigate(route: Route): void {
  window.location.hash = hrefFor(route).slice(1);
}
