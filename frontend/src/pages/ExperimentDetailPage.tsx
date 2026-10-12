import type { ReactNode } from "react";
import { Link } from "../components/Link";
import {
  Badge,
  EmptyState,
  ErrorState,
  Field,
  FieldGrid,
  Loading,
  ReadOnlyBanner,
  Section,
} from "../components/ui";
import { DiversityChart, FitnessChart } from "../charts/Charts";
import { api } from "../lib/api";
import { useApi } from "../lib/useApi";
import {
  formatDate,
  formatInteger,
  formatNumber,
  hasProgressionData,
  NOT_RECORDED,
  statusTone,
} from "../lib/format";

function value(node: unknown): ReactNode {
  if (node === null || node === undefined) return NOT_RECORDED;
  if (typeof node === "number") return formatNumber(node);
  if (typeof node === "boolean") return node ? "Yes" : "No";
  if (Array.isArray(node)) return node.length > 0 ? node.join(", ") : NOT_RECORDED;
  if (typeof node === "object") return JSON.stringify(node);
  const text = String(node).trim();
  return text.length > 0 ? text : NOT_RECORDED;
}

export function ExperimentDetailPage({ id }: { id: string }) {
  const { data, loading, error, reload } = useApi(() => api.experiment(id), [id]);

  if (loading && !data) return <Loading label={`Loading ${id}…`} />;
  if (error) {
    if (error.toLowerCase().includes("unknown experiment")) {
      return (
        <EmptyState
          title={`Unknown experiment “${id}”`}
          detail="Only artifacts discovered under results/final/** can be opened."
        />
      );
    }
    return <ErrorState message={error} onRetry={reload} />;
  }
  if (!data) return <EmptyState title="No data for this experiment" />;

  const fitness = data.fitness;
  const sources = data.fitness_sources ?? {};
  const progressionReady = hasProgressionData(data.progression);
  const diversityReady = (data.diversity ?? []).length > 0;

  return (
    <>
      <ReadOnlyBanner />

      <Section
        title={`${data.experiment} — ${data.display_label}`}
        description={data.artifact_path}
        actions={
          <>
            <Badge tone={statusTone(data.status)}>{data.status}</Badge>
            <Link href="#/experiments">← All experiments</Link>
          </>
        }
      >
        {data.status_note.text ? (
          <p className="note">
            {data.status_note.text}
            {data.status_note.source ? (
              <>
                {" "}
                <span className="muted">({data.status_note.source})</span>
              </>
            ) : null}
          </p>
        ) : null}

        <FieldGrid>
          <Field label="Batch" value={value(data.batch)} />
          <Field label="Arm" value={value(data.arm_id)} />
          <Field label="Status" value={value(data.status)} />
          <Field label="Model" value={value(data.model)} mono />
          <Field label="Endpoint" value={value(data.endpoint)} mono />
          <Field label="Task set" value={value(data.task_set)} />
          <Field label="Task count" value={value(data.task_count)} />
          <Field label="Benchmark" value={value(data.benchmark_path)} mono />
          <Field label="Population" value={value(data.population)} />
          <Field label="Generations" value={value(data.generations)} />
          <Field label="Seed" value={value(data.seed)} />
          <Field label="Recorded" value={formatDate(data.timestamp)} />
          <Field label="Comparison protocol" value={value(data.comparison_group?.replace(/_/g, " "))} />
          <Field label="Experiment id" value={value(data.experiment_id)} mono />
        </FieldGrid>
      </Section>

      {data.partial ? (
        <Section
          title="Incomplete attempt"
          description="This run never wrote result.json. The values below are the generations it did finish, copied from failure.json. They are not a completed result."
        >
          <FieldGrid>
            <Field
              label="Generations completed"
              value={formatInteger(data.partial.generations_completed)}
            />
            <Field label="Completed fitness" value={NOT_RECORDED} />
            <Field label="Recorded status" value={value(data.status)} />
          </FieldGrid>
          {data.partial.fitness_progression?.length ? (
            <div className="table-wrap">
              <table className="table table-compact">
                <thead>
                  <tr>
                    <th scope="col">Generation</th>
                    <th scope="col">Best</th>
                    <th scope="col">Average</th>
                    <th scope="col">Diversity</th>
                  </tr>
                </thead>
                <tbody>
                  {data.partial.fitness_progression.map((row) => (
                    <tr key={row.generation}>
                      <th scope="row">{row.generation}</th>
                      <td className="mono">{formatNumber(row.best_fitness)}</td>
                      <td className="mono">{formatNumber(row.average_fitness)}</td>
                      <td className="mono">{formatNumber(row.diversity)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </Section>
      ) : null}

      <Section title="Configuration" description="Values exactly as recorded in the artifact.">
        {data.configuration ? (
          <div className="table-wrap">
            <table className="table table-compact">
              <tbody>
                {Object.entries(data.configuration).map(([key, raw]) => (
                  <tr key={key}>
                    <th scope="row">{key}</th>
                    <td className="mono">{value(raw)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title="Configuration not recorded for this artifact" />
        )}
        {data.frozen_genes ? (
          <p className="note">Frozen genes: {value(data.frozen_genes)}</p>
        ) : null}
      </Section>

      <Section title="Fitness">
        <FieldGrid>
          <Field label="Best fitness" value={value(fitness?.best)} />
          <Field label="Final-generation mean" value={value(fitness?.final_generation_mean)} />
          <Field label="Mean over generations" value={value(fitness?.mean_over_generations)} />
          <Field label="Recorded mean" value={value(fitness?.mean)} />
        </FieldGrid>
        {Object.keys(sources).length > 0 ? (
          <div className="table-wrap">
            <table className="table table-compact">
              <thead>
                <tr>
                  <th scope="col">Metric</th>
                  <th scope="col">Read from</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(sources).map(([key, source]) => (
                  <tr key={key}>
                    <th scope="row">{key}</th>
                    <td className="mono">{source}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="note">No fitness fields recorded.</p>
        )}

        {data.populations ? (
          <div className="table-wrap">
            <table className="table table-compact">
              <thead>
                <tr>
                  <th scope="col">Population</th>
                  <th scope="col">Overall mean score</th>
                  <th scope="col">Generation</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(data.populations).map(([key, entry]) => (
                  <tr key={key}>
                    <th scope="row">{key}</th>
                    <td className="mono">{formatNumber(entry.overall_mean_score)}</td>
                    <td className="mono">{value(entry.generation)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </Section>

      <Section title="Generation progression">
        {progressionReady ? (
          <FitnessChart series={data.progression} />
        ) : (
          <EmptyState
            title="Generation progression not recorded"
            detail="This artifact has no per-generation fitness series."
          />
        )}
      </Section>

      <Section
        title="Diversity"
        description={
          data.diversity_preservation === false
            ? "Diversity preservation was OFF for this arm."
            : undefined
        }
      >
        {diversityReady ? (
          <>
            <DiversityChart rows={data.diversity ?? []} />
            <div className="table-wrap">
              <table className="table table-compact">
                <thead>
                  <tr>
                    <th scope="col">Gen</th>
                    <th scope="col">Diversity</th>
                    <th scope="col">Population size</th>
                    <th scope="col">Preservation triggered</th>
                    <th scope="col">Immigrants</th>
                  </tr>
                </thead>
                <tbody>
                {(data.diversity ?? []).map((row, index) => (
                  <tr key={index}>
                    <td className="mono">{value(row.generation)}</td>
                    <td className="mono">{formatNumber(row.diversity)}</td>
                    <td className="mono">{value(row.diversity_population_size)}</td>
                    <td>
                      {row.preservation_triggered === null || row.preservation_triggered === undefined
                        ? NOT_RECORDED
                        : row.preservation_triggered
                          ? "Yes"
                          : "No"}
                    </td>
                    <td className="mono">{value(row.immigrant_count)}</td>
                  </tr>
                ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <EmptyState title="Diversity not recorded" detail="No diversity field exists in this artifact." />
        )}
      </Section>

      <Section title="Lineage">
        {data.lineage ? (
          <FieldGrid>
            <Field label="Recorded" value={data.lineage.recorded ? "Yes" : value(data.lineage.recorded)} />
            <Field label="Total records" value={value(data.lineage.total_records)} />
            <Field label="Immigrant events" value={value(data.lineage.immigrant_events)} />
            <Field label="Crossover records" value={value(data.lineage.crossover_origin_records)} />
            <Field
              label="Origins"
              value={
                data.lineage.origin_counts
                  ? Object.entries(data.lineage.origin_counts)
                      .map(([key, count]) => `${key}: ${count}`)
                      .join(", ")
                  : NOT_RECORDED
              }
            />
          </FieldGrid>
        ) : (
          <EmptyState title="Lineage not recorded" />
        )}
      </Section>

      <Section title="Call accounting and telemetry">
        <FieldGrid>
          <Field label="Calls used" value={value(data.calls?.used)} />
          <Field label="Calls max" value={value(data.calls?.max)} />
          <Field label="Successful" value={value(data.calls?.successful)} />
          <Field label="Failed" value={value(data.calls?.failed)} />
          <Field label="Retries" value={value(data.calls?.retries)} />
          <Field label="Cache hits" value={value(data.calls?.cache_hits)} />
          <Field label="Cache misses" value={value(data.calls?.cache_misses)} />
          <Field label="Budget exhausted" value={value(data.calls?.budget_exhausted)} />
          <Field label="Latency mean (ms)" value={value(data.latency?.mean_ms)} />
          <Field label="Latency p95 (ms)" value={value(data.latency?.p95_ms)} />
          <Field label="Latency max (ms)" value={value(data.latency?.max_ms)} />
          <Field
            label="Tokens"
            value={
              data.tokens?.available === false
                ? `${NOT_RECORDED}${data.tokens.unavailable_reason ? ` — ${data.tokens.unavailable_reason}` : ""}`
                : value(data.tokens?.total_tokens)
            }
          />
          <Field label="Prompt tokens" value={value(data.tokens?.prompt_tokens)} />
          <Field label="Completion tokens" value={value(data.tokens?.completion_tokens)} />
        </FieldGrid>
        {data.calls?.analysis_only ? (
          <p className="note">Analysis-only artifact: no provider calls were made by this experiment.</p>
        ) : null}
      </Section>

      {data.robustness ? (
        <Section title="Robustness (k re-evaluations)">
          <FieldGrid>
            <Field label="Raw fitness" value={(data.robustness.raw_fitness ?? []).map((v) => formatNumber(v)).join(", ") || NOT_RECORDED} />
            <Field label="Mean" value={value(data.robustness.mean)} />
            <Field label="Sample SD" value={value(data.robustness.stdev)} />
            <Field label="Robustness R" value={value(data.robustness.robustness_R)} />
            <Field label="Per-task consistency" value={value(data.robustness.per_task_consistency)} />
          </FieldGrid>
        </Section>
      ) : null}

      {data.per_category ? (
        <Section title="Per-category scores">
          <div className="table-wrap">
            <table className="table table-compact">
              <thead>
                <tr>
                  <th scope="col">Category</th>
                  <th scope="col">Tasks</th>
                  <th scope="col">Mean score</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(data.per_category).map(([category, stats]) => (
                  <tr key={category}>
                    <th scope="row">{category}</th>
                    <td className="mono">{value(stats.task_count)}</td>
                    <td className="mono">{value(stats.mean_score)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      ) : null}

      <Section title="Provenance and authorization">
        {data.authorization ? (
          <FieldGrid>
            <Field label="Granted" value={value(data.authorization.granted)} />
            <Field label="Authorization batch" value={value(data.authorization.batch)} />
            <Field label="Session date" value={formatDate(data.authorization.session_date)} />
            <Field label="Batch ceiling" value={value(data.authorization.batch_ceiling)} />
            <Field label="Research question" value={value(data.authorization.research_question)} />
          </FieldGrid>
        ) : (
          <EmptyState title="No authorization block recorded in this artifact" />
        )}
        {data.authorization?.confirmation_string ? (
          <details className="details">
            <summary>Stored confirmation string (verbatim from the artifact)</summary>
            <pre className="pre">{data.authorization.confirmation_string}</pre>
          </details>
        ) : null}
        <p className="note">
          Artifact: <code>{data.artifact_path}</code>
        </p>
      </Section>

      <Section title="Recorded notes and limitations">
        {data.notes && data.notes.length > 0 ? (
          <ul className="bullet-list">
            {data.notes.map((note, index) => (
              <li key={index}>{note}</li>
            ))}
          </ul>
        ) : (
          <p className="muted">No notes recorded.</p>
        )}
        {data.limitations && data.limitations.length > 0 ? (
          <>
            <h3 className="subheading">Limitations declared in the artifact</h3>
            <ul className="bullet-list">
              {data.limitations.map((limitation, index) => (
                <li key={index}>{limitation}</li>
              ))}
            </ul>
          </>
        ) : null}
        {data.calls ? (
          <p className="muted">
            Calls recorded: {formatInteger(data.calls.used)} of {formatInteger(data.calls.max)}.
          </p>
        ) : null}
      </Section>
    </>
  );
}
