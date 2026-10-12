import { describe, expect, it } from "vitest";
import {
  comparableMetrics,
  filterExperiments,
  formatCalls,
  formatNumber,
  hasProgressionData,
  mixesProtocols,
  NOT_RECORDED,
  statusTone,
} from "./format";
import type { ExperimentSummary, Fitness } from "../types/api";

function summary(overrides: Partial<ExperimentSummary>): ExperimentSummary {
  return {
    id: "experiment_001",
    experiment: "e1_research_fresh",
    display_label: "E1 fresh",
    arm_id: null,
    batch: "final",
    status: "completed",
    model: "qwen2.5:1.5b",
    endpoint: "http://localhost:11434/v1",
    task_set: "research_fresh",
    task_count: 5,
    seed: 42,
    generations: 3,
    population: 4,
    comparison_group: "single_protocol",
    analysis_only: false,
    artifact_path: "results/final/e1/result.json",
    timestamp: null,
    calls: null,
    fitness: null,
    partial: null,
    fitness_sources: null,
    status_note: { text: null, source: null },
    ...overrides,
  };
}

describe("formatNumber", () => {
  it("renders recorded numbers with four decimals", () => {
    expect(formatNumber(0.5556)).toBe("0.5556");
  });

  it("renders null as Not recorded instead of zero", () => {
    expect(formatNumber(null)).toBe(NOT_RECORDED);
  });

  it("never invents a value for non-finite input", () => {
    expect(formatNumber(Number.NaN)).toBe(NOT_RECORDED);
    expect(formatNumber("1")).toBe(NOT_RECORDED);
  });
});

describe("formatCalls", () => {
  it("keeps both sides when recorded", () => {
    expect(formatCalls(5, 10)).toBe("5 / 10");
  });
  it("omits a missing max rather than guessing it", () => {
    expect(formatCalls(5, null)).toBe("5");
  });
  it("does not fabricate a used count", () => {
    expect(formatCalls(null, 10)).toBe(NOT_RECORDED);
  });
});

describe("filterExperiments", () => {
  const rows = [
    summary({ id: "experiment_001", experiment: "e1_research_fresh" }),
    summary({ id: "experiment_002", experiment: "e4_random_search", status: "completed" }),
    summary({ id: "experiment_003", experiment: "e16_cross_model", status: "blocked" }),
  ];

  it("returns everything for empty filters", () => {
    expect(filterExperiments(rows, { query: "", status: "", experiment: "", taskSet: "", group: "" })).toHaveLength(3);
  });

  it("filters by status", () => {
    const result = filterExperiments(rows, { query: "", status: "blocked", experiment: "", taskSet: "", group: "" });
    expect(result.map((row) => row.id)).toEqual(["experiment_003"]);
  });

  it("matches the free-text query against id, experiment and path", () => {
    const result = filterExperiments(rows, { query: "random", status: "", experiment: "", taskSet: "", group: "" });
    expect(result.map((row) => row.id)).toEqual(["experiment_002"]);
  });
});

describe("comparableMetrics", () => {
  const fit = (value: Partial<Fitness>): Fitness => ({
    best: null,
    final_generation_mean: null,
    mean_over_generations: null,
    mean: null,
    ...value,
  });

  it("requires every selection to record the metric", () => {
    const selections = [
      summary({ fitness: fit({ best: 0.5 }) }),
      summary({ fitness: fit({ best: null, mean: 0.4 }) }),
    ];
    expect(comparableMetrics(selections).map((metric) => metric.key)).toEqual([]);
  });

  it("exposes metrics recorded by all selections", () => {
    const selections = [
      summary({ fitness: fit({ best: 0.5, final_generation_mean: 0.4 }) }),
      summary({ fitness: fit({ best: 0.6, final_generation_mean: 0.5 }) }),
    ];
    expect(comparableMetrics(selections).map((metric) => metric.key)).toEqual([
      "best",
      "final_generation_mean",
    ]);
  });

  it("returns nothing when nothing is selected", () => {
    expect(comparableMetrics([])).toEqual([]);
  });
});

describe("mixesProtocols", () => {
  it("flags mixed task sets", () => {
    expect(mixesProtocols([summary({}), summary({ task_set: "other" })])).toBe(true);
  });
  it("allows a same-protocol selection", () => {
    expect(mixesProtocols([summary({}), summary({})])).toBe(false);
  });
});

describe("hasProgressionData", () => {
  it("is false for an empty series", () => {
    expect(hasProgressionData([])).toBe(false);
    expect(hasProgressionData(null)).toBe(false);
  });
  it("is true when at least one point has fitness", () => {
    expect(
      hasProgressionData([
        { series: "a", points: [{ generation: 0, best_fitness: 0.5, average_fitness: null, diversity: null }] },
      ]),
    ).toBe(true);
  });
});

describe("statusTone", () => {
  it("treats a completed arm as ok", () => {
    expect(statusTone("COMPLETED")).toBe("ok");
    expect(statusTone("COMPLETED_VIA_RECOVERY")).toBe("warn");
  });

  it("does not mistake INCOMPLETE_NOT_COMPLETED for a success", () => {
    // "INCOMPLETE_NOT_COMPLETED" contains the substring "COMPLETED".
    expect(statusTone("INCOMPLETE_NOT_COMPLETED")).toBe("warn");
    expect(statusTone("INCOMPLETE_NOT_COMPLETED")).not.toBe("ok");
  });

  it("keeps genuinely failed and blocked arms red", () => {
    expect(statusTone("BLOCKED")).toBe("danger");
    expect(statusTone("FAILED")).toBe("danger");
  });
});
