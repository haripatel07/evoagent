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
            hint={`${data.completed_artifacts} result artifacts under results/final/`}
            tone="ok"
          />
          <StatCard
            label="Unanswered research questions"
            value={formatInteger(data.unanswered_rq_count)}
            hint={data.unanswered_rqs.map((rq) => rq.id).join(", ") || "None"}
            tone={data.unanswered_rq_count > 0 ? "warn" : "ok"}
          />
          <StatCard
            label="Blocked experiments"
            value={formatInteger(data.blocked_count)}
            hint={`${data.blocked_experiments.join(", ")} — second model not installed`}
            tone="warn"
          />
          <StatCard
            label="Provider calls (E0–E15)"
            value={formatInteger(data.total_provider_calls_e0_e15)}
            hint="Sum of budget_used_calls across all completed artifacts"
          />
          <StatCard
            label="Test suite"
            value={`${formatInteger(data.test_suite.passed)} passed`}
            hint={`Verified ${data.test_suite.verified_on} · ${data.test_suite.command}`}
            tone="ok"
          />
          <StatCard
            label="Research status"
            value="Complete"
            hint="With documented limitations; E16 blocked by design"
            tone="info"
          />
        </div>
      </Section>

      <Section title="Model and provider">
        <FieldGrid>
          <Field label="Model" value={data.models.join(", ") || "Not recorded"} mono />
          <Field label="Endpoint" value={data.endpoints.join(", ") || "Not recorded"} mono />
          <Field label="Endpoint policy" value={data.endpoint_policy} mono />
          <Field label="Task sets" value={data.task_sets.join(", ") || "Not recorded"} />
          <Field label="Completed experiments" value={data.distinct_experiments.join(", ")} />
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
