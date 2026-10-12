import { Link } from "../components/Link";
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
import { formatInteger } from "../lib/format";
import { api } from "../lib/api";
import { useApi } from "../lib/useApi";

export function OverviewPage() {
  const { data, loading, error, reload } = useApi(() => api.summary(), []);

  if (loading && !data) return <Loading label="Loading project summary…" />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <EmptyState title="No summary available" />;

  return (
    <>
      <ReadOnlyBanner />

      <Section
        title="Project status"
        description={data.research_status}
        actions={<Link href="#/questions">Research questions →</Link>}
      >
        <div className="stat-grid">
          <StatCard
            label="Completed experiments"
            value={formatInteger(data.completed_experiments)}
            hint={`${formatInteger(data.completed_artifacts)} of ${formatInteger(data.total_artifacts)} artifacts under results/final/`}
            tone="ok"
          />
          <StatCard
            label="Unanswered research questions"
            value={formatInteger(data.unanswered_rq_count)}
            hint={data.unanswered_rqs.map((rq) => rq.id).join(", ") || "None"}
            tone={data.unanswered_rq_count > 0 ? "warn" : "ok"}
          />
          <StatCard
            label="Incomplete experiments"
            value={formatInteger(data.incomplete_count)}
            hint={
              data.incomplete_experiments.length
                ? `${data.incomplete_experiments.join(", ")} — executed but never wrote result.json; see provider_calls for the calls it spent`
                : "None"
            }
            tone={data.incomplete_count > 0 ? "warn" : "ok"}
          />
          <StatCard
            label="Provider calls (all artifacts)"
            value={formatInteger(data.provider_calls.total)}
            hint={`E0–E15 ${formatInteger(data.provider_calls.e0_e15)} · E16 ${formatInteger(data.provider_calls.e16_total)} (${formatInteger(data.provider_calls.e16_completed_arm)} completed + ${formatInteger(data.provider_calls.e16_incomplete_arm)} incomplete)`}
          />
          <StatCard
            label="Test suite"
            value={`${formatInteger(data.test_suite.passed)} passed`}
            hint={`Verified ${data.test_suite.verified_on} · ${data.test_suite.command}`}
            tone="ok"
          />
          <StatCard
            label="Research status"
            value={data.incomplete_count > 0 ? "Partially executed" : "Complete"}
            hint={data.research_status}
            tone="info"
          />
        </div>
      </Section>

      <Section title="Model and provider">
        <FieldGrid>
          <Field label="Model (completed)" value={data.completed_models.join(", ") || "Not recorded"} mono />
          <Field label="Models (all artifacts)" value={data.models.join(", ") || "Not recorded"} mono />
          <Field label="Endpoint" value={data.endpoints.join(", ") || "Not recorded"} mono />
          <Field label="Endpoint policy" value={data.endpoint_policy} mono />
          <Field label="Task sets" value={data.task_sets.join(", ") || "Not recorded"} />
          <Field label="Completed experiments" value={data.distinct_experiments.join(", ")} />
          <Field
            label="Incomplete experiments"
            value={data.incomplete_experiments.join(", ") || "None"}
          />
        </FieldGrid>
      </Section>

      <Section
        title="Project limitations"
        description="Negative and unavailable results are part of the record."
        actions={<Link href="#/evidence">Evidence inventory →</Link>}
      >
        <ul className="bullet-list">
          {data.limitations_headline.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
        <p className="note">
          Full list: <code>{data.sources.limitations}</code>
        </p>
      </Section>
    </>
  );
}
