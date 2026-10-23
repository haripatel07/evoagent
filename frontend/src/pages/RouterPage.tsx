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
import { formatInteger, formatNumber, formatPercent } from "../lib/format";
import { api } from "../lib/api";
import { useApi } from "../lib/useApi";

/**
 * ConfigRouter — the Review 3 flagship evidence page (default landing).
 *
 * Every figure arrives from /api/router, which reads results/router/*.json
 * at request time. While the experiment is unexecuted the report artifact is
 * absent and the page reports PREPARED / NOT EXECUTED with the frozen plan —
 * it can never invent a result the artifacts do not contain.
 */
export function RouterPage() {
  const { data, loading, error, reload } = useApi(() => api.router(), []);

  if (loading && !data) return <Loading label="Loading ConfigRouter artifacts…" />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <EmptyState title="No ConfigRouter artifacts available" />;

  const { plan, executed: runMeta, split, pool, router, report } = data;
  const executed = report.available;
  const decisionTone = executed
    ? data.decision === "POSITIVE"
      ? "ok"
      : data.decision === "NEGATIVE"
        ? "danger"
        : "warn"
    : "warn";

  return (
    <>
      <ReadOnlyBanner />

      <Section
        title="ConfigRouter — per-prompt configuration routing on IFEval"
        description={data.status}
        actions={
          <>
            <a
              className="link"
              href="http://localhost:8770"
              target="_blank"
              rel="noopener noreferrer"
            >
              Open live demo (separate) ↗
            </a>
            {" · "}
            <Link href="#/questions">Research questions →</Link>
          </>
        }
      >
        <div className="stat-grid">
          <StatCard
            label="Pre-registered decision"
            value={data.decision}
            tone={decisionTone}
            hint={executed ? "held-out test" : "experiment not executed"}
          />
          <StatCard label="Domain" value="IFEval" hint={plan.domain} />
          <StatCard
            label="Configurations evaluated"
            value={
              runMeta.available
                ? formatInteger(runMeta.config_ids?.length ?? 0)
                : formatInteger(plan.configs.candidates)
            }
            hint={
              runMeta.available
                ? `executed §${runMeta.amendment ?? "26.4"} · dev ${formatInteger(runMeta.dev_samples)} · test ${formatInteger(runMeta.test_samples)}`
                : `${formatInteger(plan.configs.prompt_templates)} templates × ${formatInteger(plan.configs.strategy_combinations)} strategies planned`
            }
          />
          <StatCard
            label="Held-out test tasks"
            value={formatInteger(plan.split.test)}
            hint={`internal holdout · seed ${plan.split.seed}`}
          />
        </div>
        <Note>
          Claim: {plan.claim} Narrative + pre-registration:{" "}
          <span className="mono">{data.documented_in}</span>. Authorization:{" "}
          <span className="mono">{data.authorization}</span>.
        </Note>
        <Note>
          The live demo runs on a separate server (port 8770) and needs{" "}
          <span className="mono">GROQ_API_KEY</span>; start both with{" "}
          <span className="mono">./scripts/demo_review3.sh</span>. It is a
          plumbing demonstration, not evidence — every figure on this page comes
          from the artifacts.
        </Note>
      </Section>

      <Section
        title="Frozen plan"
        description="Pre-registered before any run; no parameter is chosen after seeing the test set."
      >
        <FieldGrid>
          <Field label="Domain" value={plan.domain} />
          <Field label="Evidence model" value={plan.provider.model} mono />
          <Field label="Endpoint" value={plan.provider.endpoint} mono />
          <Field
            label="Temperature / max tokens"
            value={`${formatNumber(plan.provider.temperature, 1)} / ${formatInteger(plan.provider.max_tokens)}`}
          />
          <Field label="Router" value={plan.router.type} />
          <Field
            label="Tree depth / min leaf"
            value={`${formatInteger(plan.router.max_depth)} / ${formatInteger(plan.router.min_samples_leaf)}`}
          />
          <Field label="Router features" value={plan.router.features_from} />
          <Field label="Demo track (separate)" value={`${plan.demo.provider} · ${plan.demo.model}`} mono />
          {runMeta.available ? (
            <Field
              label="Executed design"
              value={`§${runMeta.amendment ?? "26.4"} ${runMeta.design} · ${runMeta.provider} ${runMeta.model ?? ""}`}
              mono
            />
          ) : null}
          {runMeta.available ? (
            <Field
              label="Executed dev / test"
              value={`${formatInteger(runMeta.dev_samples)} (${runMeta.dev_partition ?? "search"}${runMeta.dev_limit ? `, limit ${runMeta.dev_limit}` : ""}) / ${formatInteger(runMeta.test_samples)}`}
            />
          ) : null}
        </FieldGrid>
        <ul className="bullet-list">
          {plan.statistics.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
        <Note>{plan.demo.note}.</Note>
      </Section>

      <Section
        title="Data split (internal holdout)"
        description={
          split.available
            ? `Deterministic split of ${formatInteger(split.total_tasks)} official IFEval tasks — no official train split exists locally.`
            : split.message
        }
      >
        {split.available && split.partitions ? (
          <>
            <div className="table-wrap">
              <table className="table table-compact">
                <thead>
                  <tr>
                    <th scope="col">Partition</th>
                    <th scope="col">Tasks</th>
                    <th scope="col">Purpose</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <th scope="row">search</th>
                    <td>{formatInteger(split.partitions.search)}</td>
                    <td>candidate configuration search</td>
                  </tr>
                  <tr>
                    <th scope="row">dev</th>
                    <td>{formatInteger(split.partitions.dev)}</td>
                    <td>router training + best-fixed baseline selection</td>
                  </tr>
                  <tr>
                    <th scope="row">test</th>
                    <td>{formatInteger(split.partitions.test)}</td>
                    <td>one frozen evaluation (measurement only)</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <FieldGrid>
              <Field label="Seed" value={formatInteger(split.seed)} />
              <Field label="Label" value={split.label ?? ""} />
              <Field label="Manifest hash" value={split.hash ?? ""} mono />
              <Field label="Source" value={split.source} mono />
            </FieldGrid>
            {runMeta.available ? (
              <Note>
                The reduced run (§{runMeta.amendment ?? "26.4"}) selected and trained on the
                first {formatInteger(runMeta.dev_samples)} tasks of the{" "}
                <span className="mono">{runMeta.dev_partition ?? "search"}</span> partition;
                the 250-task dev partition was not used.
              </Note>
            ) : null}
          </>
        ) : null}
      </Section>

      <Section
        title="Candidate pool"
        description={pool.available ? pool.selection_rationale ?? "" : pool.message}
      >
        {pool.available ? (
          <>
            <FieldGrid>
              <Field label="Candidates evaluated" value={formatInteger(pool.candidate_count)} />
              <Field label="Selected finalists" value={formatInteger(pool.selected_count)} />
              <Field label="Source" value={pool.source} mono />
            </FieldGrid>
            {pool.selected_config_ids && pool.selected_config_ids.length > 0 ? (
              <ul className="bullet-list">
                {pool.selected_config_ids.map((id) => (
                  <li key={id} className="mono">
                    {id}
                  </li>
                ))}
              </ul>
            ) : null}
          </>
        ) : null}
      </Section>

      <Section
        title="Router"
        description={router.available ? "Pure-Python decision tree trained on the dev partition." : router.message}
      >
        {router.available ? (
          <FieldGrid>
            <Field label="Fallback config" value={router.fallback_config_id ?? ""} mono />
            <Field label="Feature count" value={formatInteger(router.feature_count)} />
            <Field label="Max depth" value={formatInteger(router.max_depth)} />
            <Field label="Min samples / leaf" value={formatInteger(router.min_samples_leaf)} />
            <Field label="Training samples" value={formatInteger(router.n_samples_train)} />
            <Field label="Source" value={router.source} mono />
          </FieldGrid>
        ) : null}
      </Section>

      <Section
        title="Held-out test results"
        description={
          report.available
            ? `${formatInteger(report.n_test_tasks)} test tasks; all systems derived from one evaluation matrix.`
            : report.message
        }
      >
        {report.available ? (
          <>
            <div className="table-wrap">
              <table className="table table-compact">
                <thead>
                  <tr>
                    <th scope="col">System</th>
                    <th scope="col">Accuracy</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <th scope="row">Best-fixed (dev-selected)</th>
                    <td>{formatPercent(report.fixed_accuracy)}</td>
                  </tr>
                  <tr>
                    <th scope="row">Dynamic (router)</th>
                    <td>{formatPercent(report.dynamic_accuracy)}</td>
                  </tr>
                  <tr>
                    <th scope="row">Uniform random</th>
                    <td>{formatPercent(report.random_accuracy)}</td>
                  </tr>
                  <tr>
                    <th scope="row">Oracle (non-deployable)</th>
                    <td>{formatPercent(report.oracle_accuracy)}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <FieldGrid>
              <Field
                label="Bootstrap 95% CI (dynamic − fixed)"
                value={
                  report.bootstrap_ci
                    ? `[${formatNumber(report.bootstrap_ci[0])}, ${formatNumber(report.bootstrap_ci[1])}]`
                    : "Not recorded"
                }
                mono
              />
              <Field label="McNemar p" value={formatNumber(report.mcnemar_p_value, 6)} />
              <Field
                label="Win / loss / tie (dynamic vs fixed)"
                value={report.win_loss_tie ? report.win_loss_tie.join(" / ") : "Not recorded"}
              />
              <Field label="Best-fixed config" value={report.best_fixed_id ?? ""} mono />
              <Field label="Matrix calls" value={formatInteger(report.total_calls)} />
              <Field label="Source" value={report.source} mono />
            </FieldGrid>
          </>
        ) : (
          <Note>
            No held-out result exists yet. The plan is frozen, the split is created and
            hashed, and the authorization gate is closed (0 provider calls). This page will
            report the pre-registered decision — positive, inconclusive, or negative — as
            soon as the gated workflow runs.
          </Note>
        )}
      </Section>

      <Section title="Test suite" description="Current-status figure, quoted from the same constant everywhere.">
        <FieldGrid>
          <Field label="Command" value={data.test_suite.command} mono />
          <Field label="Passing tests" value={formatInteger(data.test_suite.passed)} />
          <Field label="Verified on" value={data.test_suite.verified_on} />
          <Field label="Warnings" value={data.test_suite.warnings} />
        </FieldGrid>
        <Note>{data.test_suite.note}</Note>
      </Section>

      <p className="note">
        <Badge tone={executed ? decisionTone : "warn"}>{data.decision}</Badge>
      </p>
    </>
  );
}
