import { describe, expect, it } from "vitest";
import { hrefFor, parseHash } from "../app/router";

describe("hash router", () => {
  it("defaults to the ConfigRouter landing page", () => {
    expect(parseHash("")).toEqual({ name: "router" });
    expect(parseHash("#/")).toEqual({ name: "router" });
    expect(parseHash("#")).toEqual({ name: "router" });
    expect(parseHash("#/router")).toEqual({ name: "router" });
  });

  it("parses the overview page", () => {
    expect(parseHash("#/overview")).toEqual({ name: "overview" });
  });

  it("parses the experiments list", () => {
    expect(parseHash("#/experiments")).toEqual({ name: "experiments" });
  });

  it("parses a decoded experiment id", () => {
    expect(parseHash("#/experiments/e1_research_fresh")).toEqual({
      name: "experiment",
      id: "e1_research_fresh",
    });
  });

  it("round-trips encoded ids", () => {
    const route = { name: "experiment", id: "arm a/1.5b" } as const;
    expect(parseHash(hrefFor(route))).toEqual(route);
  });

  it("parses every top-level page", () => {
    expect(parseHash("#/router")).toEqual({ name: "router" });
    expect(parseHash("#/demo")).toEqual({ name: "demo" });
    expect(parseHash("#/case-study")).toEqual({ name: "case-study" });
    expect(parseHash("#/questions")).toEqual({ name: "questions" });
    expect(parseHash("#/compare")).toEqual({ name: "compare" });
    expect(parseHash("#/evidence")).toEqual({ name: "evidence" });
    expect(parseHash("#/system")).toEqual({ name: "system" });
  });

  it("parses the live demo page and builds its href", () => {
    expect(parseHash("#/demo")).toEqual({ name: "demo" });
    expect(hrefFor({ name: "demo" })).toBe("#/demo");
  });

  it("falls back to the ConfigRouter landing page for unknown paths", () => {
    expect(parseHash("#/nope")).toEqual({ name: "router" });
  });

  it("builds stable hrefs", () => {
    expect(hrefFor({ name: "router" })).toBe("#/");
    expect(hrefFor({ name: "overview" })).toBe("#/overview");
    expect(hrefFor({ name: "experiments" })).toBe("#/experiments");
    expect(hrefFor({ name: "case-study" })).toBe("#/case-study");
    expect(hrefFor({ name: "questions" })).toBe("#/questions");
    expect(hrefFor({ name: "compare" })).toBe("#/compare");
    expect(hrefFor({ name: "evidence" })).toBe("#/evidence");
    expect(hrefFor({ name: "system" })).toBe("#/system");
  });
});
