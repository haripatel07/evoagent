import { describe, expect, it } from "vitest";
import { hrefFor, parseHash } from "../app/router";

describe("hash router", () => {
  it("defaults to the demo page", () => {
    expect(parseHash("")).toEqual({ name: "demo" });
    expect(parseHash("#/")).toEqual({ name: "demo" });
    expect(parseHash("#")).toEqual({ name: "demo" });
    expect(parseHash("#/demo")).toEqual({ name: "demo" });
  });

  it("round-trips demo href", () => {
    const route = { name: "demo" } as const;
    expect(parseHash(hrefFor(route))).toEqual(route);
  });

  it("parses the demo page and builds its href", () => {
    expect(parseHash("#/demo")).toEqual({ name: "demo" });
    expect(hrefFor({ name: "demo" })).toBe("#/demo");
  });

  it("falls back to the demo page for unknown paths", () => {
    expect(parseHash("#/nope")).toEqual({ name: "demo" });
  });

  it("builds stable demo hrefs", () => {
    expect(hrefFor({ name: "demo" })).toBe("#/demo");
  });
});