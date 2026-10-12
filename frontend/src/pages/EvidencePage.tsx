import {
  EmptyState,
  ErrorState,
  Field,
  FieldGrid,
  Loading,
  ReadOnlyBanner,
  Section,
  StatCard,
} from "../components/ui";
import { api } from "../lib/api";
import { useApi } from "../lib/useApi";
import { formatCalls, formatInteger, NOT_RECORDED } from "../lib/format";

export function EvidencePage() {
  const { data, loading, error, reload } = useApi(() => api.evidence(), []);

  if (loading && !data) return <Loading label="Loading evidence inventory…" />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <EmptyState title="No evidence inventory available" />;

  const totals = data.totals ?? {};
  const live = data.live_totals ?? null;

  return (
    <>
      <ReadOnlyBanner />

      <Section
        title="Current totals"
        description="Recomputed from the artifacts on every request."
      >
        {live ? (
          <>
            <div className="stat-grid">
              <StatCard
                label="Artifacts"
                value={`${formatInteger(live.completed_artifacts)} completed / ${formatInteger(live.total_artifacts)} total`}
                hint={`${formatInteger(live.incomplete_artifacts)} incomplete (failure.json with no result.json)`}
              />
              <StatCard
                label="Provider calls"
                value={formatInteger(live.provider_calls_total)}
                hint={`E0–E15 ${formatInteger(live.provider_calls_e0_e15)} · E16 ${formatInteger(live.provider_calls_e16)}`}
              />
              <StatCard label="E16 status" value={live.e16_status} tone="warn" />
            </div>
            <p className="note">Computed from: {live.computed_from}</p>
          </>
        ) : (
          <EmptyState title="Live totals not reported by this API version" />
        )}
      </Section>

      <Section
        title="Frozen inventory snapshot"
        description={
          (data.generated ? `Recorded at ${data.generated}. ` : "") +
          (data.totals_note ?? "")
        }
      >
        <div className="stat-grid">
          {Object.entries(totals).map(([key, raw]) => (
            <StatCard
              key={key}
              label={key.replace(/_/g, " ")}
              value={typeof raw === "number" ? formatInteger(raw) : String(raw ?? NOT_RECORDED)}
            />
          ))}
        </div>
        <p className="note">{data.protected_artifacts_note}</p>
      </Section>

      <Section
        title="Experiment artifacts"
        description="Every result file discovered under results/final/**, completed and incomplete."
      >
        <div className="table-wrap">
          <table className="table table-compact">
            <thead>
              <tr>
                <th scope="col">Artifact</th>
                <th scope="col">Experiment</th>
                <th scope="col">Status</th>
                <th scope="col">Calls</th>
                <th scope="col">Model</th>
                <th scope="col">Task set</th>
              </tr>
            </thead>
            <tbody>
              {data.experiment_artifacts.map((row) => (
                <tr key={row.id}>
                  <th scope="row">
                    <a className="link" href={`#/experiments/${encodeURIComponent(row.id)}`}>
                      {row.id}
                    </a>
                    <div className="cell-sub">{row.artifact_path}</div>
                  </th>
                  <td>{row.experiment}</td>
                  <td>{row.status}</td>
                  <td className="mono">{formatCalls(row.calls_used, null)}</td>
                  <td className="mono">{row.model ?? NOT_RECORDED}</td>
                  <td>{row.task_set ?? NOT_RECORDED}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      {data.historical_artifacts.length > 0 ? (
        <Section
          title="Historical artifacts"
          description="Preserved earlier evidence retained for audit; never regenerated here."
        >
          <div className="table-wrap">
            <table className="table table-compact">
              <thead>
                <tr>
                  <th scope="col">Artifact</th>
                  <th scope="col">Path</th>
                  <th scope="col">Kind</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {data.historical_artifacts.map((row) => (
                  <tr key={`${row.id}-${row.path}`}>
                    <th scope="row">{row.id}</th>
                    <td className="mono cell-sub">{row.path}</td>
                    <td>{row.kind}</td>
                    <td>{row.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      ) : null}

      <Section
        title="Key measured results"
        description={data.key_measured_results_note ?? undefined}
      >
        <div className="table-wrap">
          <table className="table table-compact">
            <tbody>
              {Object.entries(data.key_measured_results).map(([key, raw]) => (
                <tr key={key}>
                  <th scope="row">{key}</th>
                  <td className="mono">
                    {typeof raw === "number"
                      ? String(raw)
                      : typeof raw === "string"
                        ? raw
                        : JSON.stringify(raw)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      <Section title="Audit documents">
        <FieldGrid>
          {data.audit_documents.map((path) => (
            <Field key={path} label="Document" value={path} mono />
          ))}
        </FieldGrid>
      </Section>
    </>
  );
}
