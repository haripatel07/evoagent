import type { ExperimentSummary, Fitness, ProgressionSeries } from "../types/api";

/** Text shown wherever an artifact field is absent. Never replaced by a number. */
export const NOT_RECORDED = "Not recorded";
export const UNAVAILABLE = "Unavailable";

export function isNullish(value: unknown): boolean {
  return value === null || value === undefined;
}

/** Format a recorded number; null/undefined renders as "Not recorded". */
export function formatNumber(value: unknown, digits = 4): string {
  if (isNullish(value)) return NOT_RECORDED;
  if (typeof value !== "number" || !Number.isFinite(value)) return NOT_RECORDED;
  return value.toFixed(digits);
}

export function formatInteger(value: unknown): string {
  if (isNullish(value)) return NOT_RECORDED;
  if (typeof value !== "number" || !Number.isFinite(value)) return NOT_RECORDED;
  return String(Math.trunc(value));
}

export function formatPercent(value: unknown, digits = 1): string {
  if (isNullish(value) || typeof value !== "number" || !Number.isFinite(value)) {
    return NOT_RECORDED;
  }
  return `${(value * 100).toFixed(digits)}%`;
}

/** Human label for a call-usage pair without inventing the missing side. */
export function formatCalls(used: unknown, max: unknown): string {
  if (isNullish(used)) return NOT_RECORDED;
  if (isNullish(max)) return formatInteger(used);
  return `${formatInteger(used)} / ${formatInteger(max)}`;
}

export function formatDate(value: unknown): string {
  if (isNullish(value) || typeof value !== "string") return NOT_RECORDED;
  const parsed = Date.parse(value);
  if (Number.isNaN(parsed)) return value;
  return new Date(parsed).toISOString().slice(0, 10);
}

export type StatusTone = "ok" | "warn" | "danger" | "neutral" | "info";

/** Map an artifact status string to a visual tone (presentation only). */
export function statusTone(status: string): StatusTone {
  const value = status.toUpperCase();
  // Incomplete must be checked before Completed: "INCOMPLETE_NOT_COMPLETED"
  // contains the substring "COMPLETED" and would otherwise render as a success.
  if (value.includes("INCOMPLETE")) return "warn";
  if (value.includes("BLOCKED") || value.includes("FAILED")) return "danger";
  if (value.includes("RECOVERY")) return "warn";
  if (value.includes("COMPLETED") || value === "OK" || value === "AVAILABLE") return "ok";
  if (value.includes("UNANSWER")) return "danger";
  return "neutral";
}

export function statusLabel(status: string): string {
  return String(status ?? "")
    .toLowerCase()
    .split("_")
    .map((part) => (part ? part[0].toUpperCase() + part.slice(1) : part))
    .join(" ");
}

/**
 * Short "key result" line assembled only from recorded fitness fields.
 * Missing values stay missing; nothing is derived to fill the gap.
 */
export function keyResult(fitness: Fitness | null | undefined): string {
  if (!fitness) return NOT_RECORDED;
  const parts: string[] = [];
  if (!isNullish(fitness.best)) parts.push(`best ${formatNumber(fitness.best)}`);
  if (!isNullish(fitness.final_generation_mean)) {
    parts.push(`final mean ${formatNumber(fitness.final_generation_mean)}`);
  }
  if (parts.length === 0 && !isNullish(fitness.mean)) {
    parts.push(`mean ${formatNumber(fitness.mean)}`);
  }
  return parts.length > 0 ? parts.join(" · ") : NOT_RECORDED;
}

/** True when at least one generation carries a plottable fitness value. */
export function hasProgressionData(series: ProgressionSeries[] | null | undefined): boolean {
  if (!series || series.length === 0) return false;
  return series.some((entry) =>
    entry.points.some(
      (point) => !isNullish(point.best_fitness) || !isNullish(point.average_fitness),
    ),
  );
}

export interface FilterOptions {
  query: string;
  status: string;
  experiment: string;
  taskSet: string;
  group: string;
}

/** Pure table filter used by the Experiments page (unit-tested). */
export function filterExperiments(
  experiments: ExperimentSummary[],
  options: FilterOptions,
): ExperimentSummary[] {
  const query = options.query.trim().toLowerCase();
  return experiments.filter((experiment) => {
    if (options.status && experiment.status !== options.status) return false;
    if (options.experiment && experiment.experiment !== options.experiment) return false;
    if (options.taskSet && (experiment.task_set ?? "") !== options.taskSet) return false;
    if (options.group && experiment.comparison_group !== options.group) return false;
    if (!query) return true;
    const haystack = [
      experiment.id,
      experiment.experiment,
      experiment.display_label,
      experiment.batch,
      experiment.model,
      experiment.status,
      experiment.artifact_path,
    ]
      .filter((part): part is string => typeof part === "string")
      .join(" ")
      .toLowerCase();
    return haystack.includes(query);
  });
}

export function uniqueSorted(values: (string | null)[]): string[] {
  return Array.from(new Set(values.filter((value): value is string => Boolean(value)))).sort();
}

/**
 * Metrics every selected experiment actually records, in display order.
 * A metric is only comparable when all selections carry it.
 */
export function comparableMetrics(
  selections: ExperimentSummary[],
): { key: keyof Fitness; label: string }[] {
  const candidates: { key: keyof Fitness; label: string }[] = [
    { key: "best", label: "Best fitness" },
    { key: "final_generation_mean", label: "Final-generation mean" },
    { key: "mean_over_generations", label: "Mean over generations" },
    { key: "mean", label: "Recorded mean" },
  ];
  if (selections.length === 0) return [];
  return candidates.filter((candidate) =>
    selections.every(
      (selection) =>
        selection.fitness && !isNullish(selection.fitness[candidate.key]),
    ),
  );
}

/** True when the selection mixes evaluation protocols that must not be equated. */
export function mixesProtocols(selections: ExperimentSummary[]): boolean {
  const groups = new Set(selections.map((item) => item.comparison_group));
  const taskSets = new Set(selections.map((item) => item.task_set ?? "unknown"));
  return groups.size > 1 || taskSets.size > 1;
}
