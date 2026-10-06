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
import { formatNumber, NOT_RECORDED, statusTone } from "../lib/format";
import type { ResearchQuestion } from "../types/api";

function statusToneForQuestion(status: string): "ok" | "warn" | "danger" | "info" | "neutral" {
  switch (status) {
    case "unanswered":
      return "danger";
    case "blocked":
      return "warn";
    case "answered_not_demonstrated":
      return "info";
    default:
      return "ok";
  }
}

function Measurements({ question }: { question: ResearchQuestion }) {
  if (question.measurements.length === 0) return null;
  return (
    <div className="table-wrap">
      <table className="table table-compact">
        <thead>
          <tr>
            <th scope="col">Measured quantity</th>
            <th scope="col">Value</th>
            <th scope="col">Artifact</th>
          </tr>
        </thead>
        <tbody>
          {question.measurements.map((measurement) => (
            <tr key={`${question.id}-${measurement.label}`}>
              <th scope="row">{measurement.label}</th>
              <td className="mono">
                {typeof measurement.value === "number"
                  ? formatNumber(measurement.value)
                  : measurement.value === null || measurement.value === undefined
                    ? NOT_RECORDED
                    : String(measurement.value)}
              </td>
              <td className="mono cell-sub">
                {measurement.artifact_path ?? NOT_RECORDED}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function TriggerEvidence({ question }: { question: ResearchQuestion }) {
  const rows = question.trigger_evidence;
  if (!rows || rows.length === 0) return null;
  return (
    <>
      <h3 className="subheading">
        Preservation trigger evidence — never fired in seeds 42, 43, 44
      </h3>
      <div className="table-wrap">
        <table className="table table-compact">
          <thead>
            <tr>
              <th scope="col">Replication</th>
              <th scope="col">Seed</th>
              <th scope="col">Arm</th>
              <th scope="col">Diversity by generation</th>
              <th scope="col">Triggered ({"<"} 0.5)</th>
              <th scope="col">Immigrant events</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.artifact_id}>
                <th scope="row">{row.experiment}</th>
                <td className="mono">{row.seed ?? NOT_RECORDED}</td>
                <td>{row.arm}</td>
                <td className="mono">
                  {row.diversity_by_generation.length > 0
                    ? row.diversity_by_generation
                        .map((value) => formatNumber(value, 2))
                        .join(" / ")
                    : NOT_RECORDED}
                </td>
                <td>
                  <Badge tone={row.triggered ? "ok" : "danger"}>{row.triggered ? "Yes" : "No"}</Badge>
                </td>
                <td className="mono">{row.immigrant_events}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="note">
        Trigger condition: <code>{rows[0].trigger_condition}</code>. The mechanism was implemented
        and executed three times but the strict inequality was never satisfied, so the question is
        <strong> unanswered</strong> — not answered negatively.
      </p>
    </>
  );
}

function AblationEvidence({ question }: { question: ResearchQuestion }) {
  const rows = question.ablation_evidence;
  if (!rows || rows.length === 0) return null;
  return (
    <>
      <h3 className="subheading">E14 gene ablation (single seed 42)</h3>
      <div className="table-wrap">
        <table className="table table-compact">
          <thead>
            <tr>
              <th scope="col">Arm</th>
              <th scope="col">Best fitness</th>
              <th scope="col">Final-generation mean</th>
              <th scope="col">Mean over generations</th>
              <th scope="col">Calls</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.artifact_id}>
                <th scope="row">{row.arm_label ?? row.artifact_id}</th>
                <td className="mono">{formatNumber(row.best_fitness)}</td>
                <td className="mono">{formatNumber(row.final_generation_mean)}</td>
                <td className="mono">{formatNumber(row.mean_over_generations)}</td>
                <td className="mono">
                  {row.calls_used === null ? NOT_RECORDED : row.calls_used}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="note">
        All arms reached the same best fitness; only means differ. No gene can be called
        &quot;important&quot; from a single-seed ablation.
      </p>
    </>
  );
}

export function ResearchQuestionsPage() {
  const { data, loading, error, reload } = useApi(() => api.researchQuestions(), []);

  if (loading && !data) return <Loading label="Loading research questions…" />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <EmptyState title="No research questions available" />;

  return (
    <>
      <ReadOnlyBanner />

      <Section
        title="Research questions"
        description={`Exact documented questions and their evidence. Source: ${data.source}`}
      >
        <div className="card-list">
          {data.questions.map((question) => (
            <article className="card" key={question.id}>
              <header className="card-head">
                <span className="card-id">{question.id}</span>
                <Badge tone={statusToneForQuestion(question.status)}>
                  {question.status_label}
                </Badge>
              </header>
              <p className="card-question">{question.question}</p>

              <dl className="field-grid">
                <div className="field">
                  <dt>Evidence experiments</dt>
                  <dd>
                    {question.evidence_experiments.length > 0
                      ? question.evidence_experiments.join(", ")
                      : "None — blocked"}
                  </dd>
                </div>
                <div className="field">
                  <dt>Status</dt>
                  <dd>
                    <Badge tone={statusTone(question.status_label)}>{question.status_label}</Badge>
                  </dd>
                </div>
              </dl>

              <Measurements question={question} />
              <TriggerEvidence question={question} />
              <AblationEvidence question={question} />

              <h3 className="subheading">Conclusion</h3>
              <p>{question.conclusion}</p>

              <h3 className="subheading">Limitations</h3>
              <ul className="bullet-list">
                {question.limitations.map((limitation, index) => (
                  <li key={index}>{limitation}</li>
                ))}
              </ul>
              <p className="muted">Source: {question.source}</p>
            </article>
          ))}
        </div>
      </Section>
    </>
  );
}
