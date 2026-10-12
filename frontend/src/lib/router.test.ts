import { describe, expect, it } from "vitest";
import { hrefFor, parseHash } from "../app/router";

describe("hash router", () => {
  it("defaults to the overview page", () => {
    expect(parseHash("")).toEqual({ name: "overview" });
    expect(parseHash("#/")).toEqual({ name: "overview" });
    expect(parseHash("#")).toEqual({ name: "overview" });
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
    expect(parseHash("#/case-study")).toEqual({ name: "case-study" });
    expect(parseHash("#/questions")).toEqual({ name: "questions" });
    expect(parseHash("#/compare")).toEqual({ name: "compare" });
    expect(parseHash("#/evidence")).toEqual({ name: "evidence" });
    expect(parseHash("#/system")).toEqual({ name: "system" });
  });

  it("falls back to overview for unknown paths", () => {
    expect(parseHash("#/nope")).toEqual({ name: "overview" });
  });

  it("builds stable hrefs", () => {
    expect(hrefFor({ name: "overview" })).toBe("#/");
    expect(hrefFor({ name: "experiments" })).toBe("#/experiments");
    expect(hrefFor({ name: "case-study" })).toBe("#/case-study");
    expect(hrefFor({ name: "questions" })).toBe("#/questions");
    expect(hrefFor({ name: "compare" })).toBe("#/compare");
    expect(hrefFor({ name: "evidence" })).toBe("#/evidence");
    expect(hrefFor({ name: "system" })).toBe("#/system");
  });
});
