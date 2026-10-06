import { useMemo, useState } from "react";
import { ComparisonBars } from "../charts/Charts";
import {
  Badge,
  EmptyState,
  ErrorState,
  Loading,
  ReadOnlyBanner,
  Section,
} from "../components/ui";
import { api } from "../lib/api";
import { useApi } from "../lib/useApi";
import {
  comparableMetrics,
  formatCalls,
  formatNumber,
  mixesProtocols,
  NOT_RECORDED,
} from "../lib/format";

const MAX_SELECTION = 6;

export function ComparisonPage() {
  const { data, loading, error, reload } = useApi(() => api.experiments(), []);
  const [selected, setSelected] = useState<string[]>([]);
  const [metricKey, setMetricKey] = useState<string>("best");

  const byId = useMemo(() => new Map((data ?? []).map((row) => [row.id, row])), [data]);
  const selections = useMemo(
    () =>
      selected
        .map((id) => byId.get(id))
        .filter((row): row is NonNullable<typeof row> => Boolean(row)),
    [selected, byId],
  );

  const metrics = useMemo(() => comparableMetrics(selections), [selections]);
  const activeMetric = metrics.find((metric) => metric.key === metricKey) ?? metrics[0];
  const protocolConflict = useMemo(() => mixesProtocols(selections), [selections]);

  if (loading && !data) return <Loading label="Loading experiments for comparison…" />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data || data.length === 0) {
    return <EmptyState title="No experiments available to compare" />;
  }

  const toggle = (id: string) => {
    setSelected((current) => {
      if (current.includes(id)) return current.filter((value) => value !== id);
      if (current.length >= MAX_SELECTION) return current;
      return [...current, id];
    });
  };

  const chartData = activeMetric
    ? selections.map((row) => ({
        label: row.id.replace(/^experiment_0?/, "").slice(0, 24) || row.id,
        value: row.fitness?.[activeMetric.key] ?? null,
      }))
    : [];

  return (
    <>
      <ReadOnlyBanner />

      <Section
        title="Comparison"
        description="Side-by-side view of explicitly selected artifacts. Nothing is averaged across protocols."
        actions={<span className="muted">{selections.length} / {MAX_SELECTION} selected</span>}
      >
        <div className="compare-picker">
          {data.map((row) => {
            const isSelected = selected.includes(row.id);
            const disabled = !isSelected && selected.length >= MAX_SELECTION;
            return (
              <label
                key={row.id}
                className={isSelected ? "chip selected" : disabled ? "chip disabled" : "chip"}
              >
                <input
                  type="checkbox"
                  checked={isSelected}
                  disabled={disabled}
                  onChange={() => toggle(row.id)}
                />
                <span className="chip-label">{row.id}</span>
                <span className="chip-sub">
                  {row.experiment} · {row.task_set ?? NOT_RECORDED}
                </span>
              </label>
            );
          })}
        </div>

        {selections.length === 0 ? (
          <EmptyState
            title="Select at least two experiments"
            detail="Only artifacts recorded with the same task set and evaluation protocol are safe to compare numerically."
          />
        ) : (
          <>
            {protocolConflict ? (
              <div className="callout callout-warn" role="note">
                <strong>Mixed protocols selected.</strong> These artifacts use different task sets
                or evaluation protocols; their fitness numbers are not directly comparable. Each is
                shown as recorded and is never pooled.
              </div>
            ) : null}

            <div className="table-wrap">
              <table className="table table-compact">
                <thead>
                  <tr>
                    <th scope="col">Artifact</th>
                    <th scope="col">Experiment</th>
                    <th scope="col">Status</th>
                    <th scope="col">Task set</th>
                    <th scope="col">Calls</th>
                    <th scope="col">Best fitness</th>
                    <th scope="col">Final mean</th>
                    <th scope="col">Mean over gens</th>
                  </tr>
                </thead>
                <tbody>
                  {selections.map((row) => (
                    <tr key={row.id}>
                      <th scope="row">
                        <a className="link" href={`#/experiments/${encodeURIComponent(row.id)}`}>
                          {row.id}
                        </a>
                      </th>
                      <td>{row.experiment}</td>
                      <td>
                        <Badge tone={row.status === "completed" ? "ok" : "neutral"}>
                          {row.status}
                        </Badge>
                      </td>
                      <td>{row.task_set ?? NOT_RECORDED}</td>
                      <td className="mono">{formatCalls(row.calls?.used, row.calls?.max)}</td>
                      <td className="mono">{formatNumber(row.fitness?.best)}</td>
                      <td className="mono">{formatNumber(row.fitness?.final_generation_mean)}</td>
                      <td className="mono">{formatNumber(row.fitness?.mean_over_generations)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {metrics.length > 1 ? (
              <label className="filter filter-inline">
                <span>Metric</span>
                <select value={activeMetric?.key} onChange={(event) => setMetricKey(event.target.value)}>
                  {metrics.map((metric) => (
                    <option key={metric.key} value={metric.key}>
                      {metric.label}
                    </option>
                  ))}
                </select>
              </label>
            ) : null}

            {activeMetric && chartData.some((row) => row.value !== null) ? (
              <div className="chart-block">
                <h3 className="subheading">{activeMetric.label}</h3>
                <ComparisonBars data={chartData} />
              </div>
            ) : (
              <EmptyState
                title="No metric is recorded across every selection"
                detail="Each selected artifact must record the same field before it can be charted together. Use the table above for per-artifact values."
              />
            )}
          </>
        )}
      </Section>
    </>
  );
}
