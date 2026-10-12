import { useMemo, useState } from "react";
import { Link } from "../components/Link";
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
  filterExperiments,
  formatCalls,
  keyResult,
  NOT_RECORDED,
  statusLabel,
  statusTone,
  uniqueSorted,
} from "../lib/format";

export function ExperimentsPage() {
  const { data, loading, error, reload } = useApi(() => api.experiments(), []);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [experiment, setExperiment] = useState("");
  const [taskSet, setTaskSet] = useState("");
  const [group, setGroup] = useState("");

  const rows = useMemo(
    () => filterExperiments(data ?? [], { query, status, experiment, taskSet, group }),
    [data, query, status, experiment, taskSet, group],
  );

  const statuses = useMemo(() => uniqueSorted((data ?? []).map((row) => row.status)), [data]);
  const experiments = useMemo(
    () => uniqueSorted((data ?? []).map((row) => row.experiment)),
    [data],
  );
  const taskSets = useMemo(() => uniqueSorted((data ?? []).map((row) => row.task_set)), [data]);
  const groups = useMemo(
    () => uniqueSorted((data ?? []).map((row) => row.comparison_group)),
    [data],
  );

  if (loading && !data) return <Loading label="Loading experiment artifacts…" />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data || data.length === 0) {
    return (
      <EmptyState
        title="No experiment artifacts found"
        detail="The read-only API found no result.json or unsuperseded failure.json under results/final/."
      />
    );
  }

  const reset = () => {
    setQuery("");
    setStatus("");
    setExperiment("");
    setTaskSet("");
    setGroup("");
  };

  return (
    <>
      <ReadOnlyBanner />

      <Section
        title="Experiments"
        description={`${rows.length} of ${data.length} result artifacts (completed and incomplete). Select a row for full detail.`}
        actions={
          <button type="button" className="button button-ghost" onClick={reset}>
            Clear filters
          </button>
        }
      >
        <div className="filters" role="search">
          <label className="filter">
            <span>Search</span>
            <input
              type="search"
              value={query}
              placeholder="id, label, batch, model, path…"
              onChange={(event) => setQuery(event.target.value)}
            />
          </label>
          <label className="filter">
            <span>Status</span>
            <select value={status} onChange={(event) => setStatus(event.target.value)}>
              <option value="">All</option>
              {statuses.map((value) => (
                <option key={value} value={value}>
                  {statusLabel(value)}
                </option>
              ))}
            </select>
          </label>
          <label className="filter">
            <span>Experiment</span>
            <select value={experiment} onChange={(event) => setExperiment(event.target.value)}>
              <option value="">All</option>
              {experiments.map((value) => (
                <option key={value} value={value}>
                  {value}
                </option>
              ))}
            </select>
          </label>
          <label className="filter">
            <span>Task set</span>
            <select value={taskSet} onChange={(event) => setTaskSet(event.target.value)}>
              <option value="">All</option>
              {taskSets.map((value) => (
                <option key={value} value={value}>
                  {value}
                </option>
              ))}
            </select>
          </label>
          <label className="filter">
            <span>Protocol</span>
            <select value={group} onChange={(event) => setGroup(event.target.value)}>
              <option value="">All</option>
              {groups.map((value) => (
                <option key={value} value={value}>
                  {value.replace(/_/g, " ")}
                </option>
              ))}
            </select>
          </label>
        </div>

        {rows.length === 0 ? (
          <EmptyState
            title="No experiments match these filters"
            detail="Clear the filters to see all artifacts."
          />
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">Artifact</th>
                  <th scope="col">Experiment</th>
                  <th scope="col">Batch</th>
                  <th scope="col">Status</th>
                  <th scope="col">Model</th>
                  <th scope="col">Tasks</th>
                  <th scope="col">Calls</th>
                  <th scope="col">Key result</th>
                  <th scope="col">Note</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id}>
                    <td>
                      <Link href={`#/experiments/${encodeURIComponent(row.id)}`}>
                        {row.id}
                      </Link>
                      <div className="cell-sub">{row.artifact_path}</div>
                    </td>
                    <td>
                      {row.experiment}
                      {row.display_label && row.display_label !== row.experiment ? (
                        <div className="cell-sub">{row.display_label}</div>
                      ) : null}
                    </td>
                    <td>{row.batch ?? NOT_RECORDED}</td>
                    <td>
                      <Badge tone={statusTone(row.status)}>{row.status}</Badge>
                    </td>
                    <td className="mono">{row.model ?? NOT_RECORDED}</td>
                    <td>{row.task_set ?? NOT_RECORDED}</td>
                    <td className="mono">
                      {formatCalls(row.calls?.used, row.calls?.max)}
                    </td>
                    <td>{keyResult(row.fitness)}</td>
                    <td className="cell-note">{row.status_note.text ?? NOT_RECORDED}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>
    </>
  );
}
