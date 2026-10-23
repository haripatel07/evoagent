import type { ReactNode } from "react";
import { hrefFor, type Route } from "../app/router";

export interface NavItem {
  route: Route;
  label: string;
}

export const NAV_ITEMS: NavItem[] = [
  { route: { name: "router" }, label: "ConfigRouter" },
  { route: { name: "demo" }, label: "Live Demo" },
  { route: { name: "overview" }, label: "Overview" },
  { route: { name: "experiments" }, label: "Experiments" },
  { route: { name: "case-study" }, label: "Case Study" },
  { route: { name: "questions" }, label: "Research Questions" },
  { route: { name: "compare" }, label: "Comparison" },
  { route: { name: "evidence" }, label: "Evidence" },
  { route: { name: "system" }, label: "System" },
];

function isActive(current: Route, item: Route): boolean {
  if (item.name !== current.name) return false;
  if (item.name === "experiments" && current.name === "experiment") return true;
  return true;
}

export function Layout({
  current,
  children,
}: {
  current: Route;
  children: ReactNode;
}) {
  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            EA
          </span>
          <div>
            <h1>EvoAgent</h1>
            <p>Evolutionary Optimization of AI-Agent Configurations</p>
          </div>
        </div>
        <nav className="nav" aria-label="Primary">
          {NAV_ITEMS.map((item) => (
            <a
              key={hrefFor(item.route)}
              href={hrefFor(item.route)}
              className={isActive(current, item.route) ? "nav-link active" : "nav-link"}
              aria-current={isActive(current, item.route) ? "page" : undefined}
            >
              {item.label}
            </a>
          ))}
        </nav>
      </header>

      <main className="content" id="main">
        {children}
      </main>

      <footer className="footer">
        <span>Read-only · GET only · local artifacts only</span>
        <span>Descriptive results · no significance tests · single model (qwen2.5:1.5b)</span>
      </footer>
    </div>
  );
}
