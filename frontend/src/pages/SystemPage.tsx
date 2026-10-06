import {
  EmptyState,
  ErrorState,
  Field,
  FieldGrid,
  Loading,
  ReadOnlyBanner,
  Section,
} from "../components/ui";
import { api } from "../lib/api";
import { useApi } from "../lib/useApi";
import { formatInteger } from "../lib/format";

export function SystemPage() {
  const { data, loading, error, reload } = useApi(() => api.system(), []);

  if (loading && !data) return <Loading label="Loading system information…" />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <EmptyState title="No system information available" />;

  return (
    <>
      <ReadOnlyBanner />

      <Section title="System" description={`${data.name} ${data.version}`}>
        <FieldGrid>
          <Field label="Model" value={data.model} mono />
          <Field label="Endpoint" value={data.endpoint} mono />
          <Field
            label="Test suite"
            value={`${formatInteger(data.test_suite.passed)} passed · verified ${data.test_suite.verified_on}`}
          />
          <Field label="Command" value={data.test_suite.command} mono />
        </FieldGrid>
        <p className="note">{data.test_suite.note}</p>
      </Section>

      <Section title="Architecture">
        <ul className="bullet-list">
          {data.architecture.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </Section>

      <Section title="Execution model">
        <div className="table-wrap">
          <table className="table table-compact">
            <tbody>
              {Object.entries(data.execution_model).map(([key, value]) => (
                <tr key={key}>
                  <th scope="row">{key}</th>
                  <td>{value}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      <Section title="Reproducibility">
        <div className="table-wrap">
          <table className="table table-compact">
            <thead>
              <tr>
                <th scope="col">Action</th>
                <th scope="col">Command</th>
              </tr>
            </thead>
            <tbody>
              {data.reproducibility.map((row) => (
                <tr key={row.action}>
                  <th scope="row">{row.action}</th>
                  <td className="mono">{row.command}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      <Section title="Dashboard">
        <div className="table-wrap">
          <table className="table table-compact">
            <tbody>
              {Object.entries(data.dashboard).map(([key, raw]) => (
                <tr key={key}>
                  <th scope="row">{key}</th>
                  <td className="mono">
                    {typeof raw === "string" ? raw : JSON.stringify(raw)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>
    </>
  );
}
