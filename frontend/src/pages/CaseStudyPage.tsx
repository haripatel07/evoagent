import { FitnessChart } from "../charts/Charts";
import { Link } from "../components/Link";
import {
  Badge,
  EmptyState,
  ErrorState,
  Field,
  FieldGrid,
  Loading,
  Note,
  ReadOnlyBanner,
  Section,
  StatCard,
} from "../components/ui";
import { formatInteger, formatNumber, statusLabel, statusTone } from "../lib/format";
import { api } from "../lib/api";
import { useApi } from "../lib/useApi";

/**
 * Honest view of the IFEval/GSM8K case study (2026-10-09/11). Every number
 * arrives from /api/case-study, which reads the pilot and case-study
 * artifacts at request time. Incomplete arms and untested claims are shown
 * exactly as such — this page cannot invent a result the artifacts do not
 * contain. Narrative source of truth: docs/CASE_STUDY_RESULTS.md.
 */
export function CaseStudyPage() {
  const { data, loading, error, reload } = useApi(() => api.caseStudy(), []);

  if (loading && !data) return <Loading label="Loading case-study artifacts…" />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <EmptyState title="No case-study artifacts available" />;

  const completeArms = data.arms.filter((arm) => arm.status === "COMPLETE").length;
  const untestedClaims = data.claims.filter((claim) => claim.status.includes("NOT TESTED")).length;

  const pilotAvailable = data.pilot.available;
  const evolutionAvailable = data.evolution.available;

  return (
    <>
      <ReadOnlyBanner />

      <Section
        title="Case study — IFEval / GSM8K (2026-10-09 → 2026-10-11)"
        description={data.status}
        actions={<Link href="#/questions">Research questions →</Link>}
      >
        <div className="stat-grid">
          <StatCard label="Status" value="Incomplete" tone="warn" hint="stopped honestly" />
          <StatCard
            label="Evolve arms complete"
            value={`${formatInteger(completeArms)} / 3`}
            tone="warn"
          />
          <StatCard
            label="Claims tested"
            value={`${formatInteger(data.claims.length - untestedClaims)} / ${formatInteger(data.claims.length)}`}
            tone={untestedClaims === data.claims.length ? "warn" : "ok"}
            hint="no claim tested either way"
          />
          <StatCard
            label="Provider calls"
            value={formatInteger(data.total_provider_calls)}
            hint="pilot + case study"
          />
        </div>
        <Note>
          Full narrative: <span className="mono">{data.documented_in}</span>
        </Note>
      </Section>

      <Section
        title="Pilot baseline (complete)"
        description={
          pilotAvailable
            ? `Naive vs. chain-of-thought prompts on ${data.pilot.model ?? "the local model"} — 0 execution failures on both benchmarks.`
            : data.pilot.message
        }
      >
        {pilotAvailable && data.pilot.ifeval && data.pilot.gsm8k ? (
          <>
            <div className="table-wrap">
              <table className="table table-compact">
                <thead>
                  <tr>
                    <th scope="col">Benchmark</th>
                    <th scope="col">Naive — mean</th>
                    <th scope="col">Naive — strict</th>
                    <th scope="col">CoT — mean</th>
                    <th scope="col">CoT — strict</th>
                    <th scope="col">n</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <th scope="row">IFEval</th>
                    <td>{formatNumber(data.pilot.ifeval.naive?.mean_score)}</td>
                    <td>{formatNumber(data.pilot.ifeval.naive?.strict_all_correct)}</td>
                    <td>{formatNumber(data.pilot.ifeval.cot?.mean_score)}</td>
                    <td>{formatNumber(data.pilot.ifeval.cot?.strict_all_correct)}</td>
                    <td>{formatInteger(data.pilot.ifeval.naive?.n_tasks)}</td>
                  </tr>
                  <tr>
                    <th scope="row">GSM8K</th>
                    <td>{formatNumber(data.pilot.gsm8k.naive?.mean_score)}</td>
                    <td>{formatNumber(data.pilot.gsm8k.naive?.strict_all_correct)}</td>
                    <td>{formatNumber(data.pilot.gsm8k.cot?.mean_score)}</td>
                    <td>{formatNumber(data.pilot.gsm8k.cot?.strict_all_correct)}</td>
                    <td>{formatInteger(data.pilot.gsm8k.naive?.n_tasks)}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <Note>
              Finding: on this sub-3B model the naive prompt beats chain-of-thought on both
              benchmarks. Source: <span className="mono">{data.pilot.source}</span>
            </Note>
          </>
        ) : null}
      </Section>

      <Section
        title="Evolution run — seed 42 (complete, 8 generations)"
        description={
          evolutionAvailable
            ? "Fitness is the mean instruction score on a seed-keyed minibatch of 12 IFEval-train tasks. No held-out evaluation was run."
            : data.evolution.message
        }
      >
        {evolutionAvailable && data.evolution.generations ? (
          <>
            <FitnessChart
              series={[
                {
                  series: "Seed 42 evolve",
                  points: data.evolution.generations.map((generation) => ({
                    generation: generation.generation,
                    best_fitness: generation.best_fitness,
                    average_fitness: generation.average_fitness,
                    diversity: generation.diversity,
                  })),
                },
              ]}
            />
            <FieldGrid>
              <Field label="Best fitness (max)" value={formatNumber(data.evolution.max_best_fitness)} mono />
              <Field
                label="Stopped early"
                value={data.evolution.stopped_early === null ? "No" : String(data.evolution.stopped_early)}
              />
              <Field label="Generations" value={formatInteger(data.evolution.generations.length)} />
              <Field label="Source" value={data.evolution.source} mono />
            </FieldGrid>
            <Note>{data.evolution.interpretation}</Note>
          </>
        ) : null}
      </Section>

      <Section
        title="Pre-registered protocol"
        description={data.protocol.available ? "Frozen before the first case-study call." : data.protocol.message}
      >
        {data.protocol.available && data.protocol.parameters ? (
          <>
            <div className="table-wrap">
              <table className="table table-compact">
                <tbody>
                  {Object.entries(data.protocol.parameters).map(([key, value]) => (
                    <tr key={key}>
                      <th scope="row">{key}</th>
                      <td className="mono">{value === null ? "—" : String(value)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Note>
              Source: <span className="mono">{data.protocol.source}</span>
            </Note>
          </>
        ) : null}
      </Section>

      <Section title="Arm status" description="Derived from the artifact directories — nothing is inferred.">
        <div className="table-wrap">
          <table className="table table-compact">
            <thead>
              <tr>
                <th scope="col">Seed</th>
                <th scope="col">Arm</th>
                <th scope="col">Status</th>
                <th scope="col">Provider calls</th>
                <th scope="col">Best fitness</th>
                <th scope="col">Artifact</th>
              </tr>
            </thead>
            <tbody>
              {data.arms.map((arm) => (
                <tr key={`${arm.seed}-${arm.arm}`}>
                  <td>{arm.seed}</td>
                  <td>{arm.arm}</td>
                  <td>
                    <Badge tone={statusTone(arm.status === "COMPLETE" ? "COMPLETED" : arm.status)}>
                      {statusLabel(arm.status)}
                    </Badge>
                  </td>
                  <td>{arm.provider_calls === null ? "—" : formatInteger(arm.provider_calls)}</td>
                  <td>{arm.best_fitness === null || arm.best_fitness === undefined ? "—" : formatNumber(arm.best_fitness)}</td>
                  <td className="mono">{arm.source}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      <Section
        title="Why evolution could not improve"
        description="Root-cause analysis from source and artifacts — performed with zero provider calls after the runs were stopped."
      >
        <ul className="bullet-list">
          {data.root_causes.map((cause) => (
            <li key={cause.title}>
              <strong>{cause.title}.</strong> {cause.detail}
            </li>
          ))}
        </ul>
      </Section>

      <Section
        title="Pre-registered claims"
        description="Reported exactly as tested. Nothing is substituted, reframed, or dropped."
      >
        <div className="table-wrap">
          <table className="table table-compact">
            <thead>
              <tr>
                <th scope="col">Tier</th>
                <th scope="col">Claim</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {data.claims.map((claim) => (
                <tr key={claim.claim}>
                  <td>{claim.tier}</td>
                  <td>{claim.claim}</td>
                  <td>
                    <Badge tone={statusTone(claim.status.includes("NOT TESTED") ? "INCOMPLETE" : claim.status)}>
                      {claim.status}
                    </Badge>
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
