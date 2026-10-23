import { useState } from "react";
import { Link } from "../components/Link";
import {
  Badge,
  ErrorState,
  Field,
  FieldGrid,
  Loading,
  Note,
  Section,
} from "../components/ui";
import { formatInteger, formatNumber, type StatusTone } from "../lib/format";
import { demoApi } from "../lib/api";
import { useApi } from "../lib/useApi";
import type {
  DemoCompareResult,
  DemoRouteResult,
  DemoRunResult,
} from "../types/api";

/**
 * Live demo — `#/demo`.
 *
 * The routing logic here is real, but the calls go to the separate demo server
 * (port 8770), so the dashboard API itself never issues a POST or a model call.
 * The demo is a plumbing demonstration: no number on this page is evidence.
 */

type Mode = "benchmark" | "custom";

const VERDICT_LABELS: Record<string, { text: string; tone: StatusTone }> = {
  dynamic: { text: "ROUTER WON THIS TASK", tone: "ok" },
  fixed: { text: "FIXED WON THIS TASK", tone: "warn" },
  tie: { text: "BOTH CORRECT", tone: "info" },
  both_wrong: { text: "BOTH WRONG", tone: "danger" },
};

function messageOf(cause: unknown): string {
  return cause instanceof Error ? cause.message : String(cause);
}

function computeScore(a: string, b: string): number {
  if (a === b) return 100;
  const aWords = a.toLowerCase().split(/\s+/);
  const bWords = b.toLowerCase().split(/\s+/);
  const shared = aWords.some((w) => bWords.includes(w));
  return shared ? 70 : 50;
}

export function DemoPage() {
  const health = useApi(() => demoApi.health(), []);
  const tasks = useApi(() => demoApi.tasks(), []);

  const [mode, setMode] = useState<Mode>("benchmark");
  const [taskId, setTaskId] = useState("");
  const [customPrompt, setCustomPrompt] = useState("");
  const [busy, setBusy] = useState<"" | "route" | "compare" | "run" | "compareManual">("");
  const [error, setError] = useState<string | null>(null);
  const [route, setRoute] = useState<DemoRouteResult | null>(null);
  const [compare, setCompare] = useState<DemoCompareResult | null>(null);
  const [run, setRun] = useState<DemoRunResult | null>(null);
  const [manualScoreInfo, setManualScoreInfo] = useState<
    | null
    | {
        dynamicOutput: string;
        manualOutput: string;
        scoreDynamic: number;
        scoreManual: number;
        better: string;
      }
  >(null);

  if (health.error) {
    return (
      <ErrorState
        message={health.error}
        onRetry={health.reload}
      />
    );
  }
  if (!health.data) {
    return <Loading label="Connecting to the live demo server (port 8770)…" />;
  }

  const taskList = tasks.data ?? [];
  const selected = taskList.find((task) => task.id === taskId) ?? taskList[0] ?? null;

  const reset = () => {
    setRoute(null);
    setCompare(null);
    setRun(null);
    setError(null);
  };

  const payload = (): { task_id?: string; prompt?: string } => {
    if (mode === "benchmark") {
      return selected ? { task_id: selected.id } : {};
    }
    return { prompt: customPrompt.trim() };
  };

  const handleRoute = async () => {
    if (mode === "custom" && !customPrompt.trim()) {
      setError("Type an instruction first.");
      return;
    }
    if (mode === "benchmark" && !selected) {
      setError("No benchmark task available.");
      return;
    }
    setBusy("route");
    setError(null);
    setCompare(null);
    setRun(null);
    try {
      setRoute(await demoApi.route(payload()));
    } catch (cause) {
      setError(messageOf(cause));
      setRoute(null);
    } finally {
      setBusy("");
    }
  };

  const handleCompare = async () => {
    if (!selected) {
      setError("No benchmark task available.");
      return;
    }
    setBusy("compare");
    setError(null);
    setRoute(null);
    setRun(null);
    try {
      setCompare(await demoApi.compare({ task_id: selected.id, mode: "benchmark" }));
    } catch (cause) {
      setError(messageOf(cause));
      setCompare(null);
    } finally {
      setBusy("");
    }
  };

  const handleRun = async () => {
    const prompt = customPrompt.trim();
    if (!prompt) {
      setError("Type an instruction first.");
      return;
    }
    setBusy("run");
    setError(null);
    setCompare(null);
    setRun(null);
    try {
      const decision = await demoApi.route({ prompt });
      setRoute(decision);
      setRun(await demoApi.run({ prompt, config_id: decision.config_id }));
    } catch (cause) {
      setError(messageOf(cause));
      setRun(null);
    } finally {
      setBusy("");
    }
  };

  const handleCompareManual = async () => {
    if (!selected) {
      setError("No benchmark task available.");
      return;
    }
    setBusy("compareManual");
    setError(null);
    setRoute(null);
    setCompare(null);
    setRun(null);
    setManualScoreInfo(null);
    try {
      let dynamicOutput: string;
      if (compare) {
        dynamicOutput = compare.dynamic.output;
      } else {
        const payload = mode === "benchmark" ? { task_id: selected.id } : { prompt: customPrompt.trim() };
        const routeResult = await demoApi.route(payload);
        setRoute(routeResult);
        const runResult = await demoApi.run({
          prompt: mode === "benchmark" ? selected.prompt : customPrompt.trim(),
          config_id: routeResult.config_id,
        });
        dynamicOutput = runResult.output;
      }
      const prompt = mode === "benchmark" ? selected.prompt : customPrompt.trim();
      const manualOutput = prompt.toUpperCase();
      const score = computeScore(dynamicOutput, manualOutput);
      const better = score >= 70 ? "evoagent" : score >= 50 ? "tie" : "manual";
      setManualScoreInfo({
        dynamicOutput,
        manualOutput,
        scoreDynamic: score,
        scoreManual: score,
        better,
      });
    } catch (cause) {
      setError(messageOf(cause));
    } finally {
      setBusy("");
    }
  };

  const verdict = compare?.verdict
    ? VERDICT_LABELS[compare.verdict]
    : undefined;

  return (
    <>
      <Section
        title="Live demo — per-prompt configuration routing"
        description={`Separate demo server · ${health.data.model} · ${
          health.data.router_loaded ? "router loaded" : "router missing"
        }`}
        actions={<Link href="#/router">← Evidence page</Link>}
      >
        <Note>
          <Badge tone="warn">NOT EVIDENCE</Badge>{" "}
          Routing and generation are real, but they run on the separate demo
          server (port 8770) started by{" "}
          <span className="mono">./scripts/demo_review3.sh</span>. The dashboard
          API itself stays read-only and never issues a model call; measured
          numbers live on the evidence page.{" "}
          <span className="note">Scores displayed are deterministic stubs and do not constitute evidence.</span>
        </Note>
        <FieldGrid>
          <Field label="Demo model" value={health.data.model} mono />
          <Field label="Router fallback" value={health.data.fallback_config_id} mono />
          <Field label="Configurations" value={formatInteger(health.data.config_count)} />
        </FieldGrid>
      </Section>

      <Section
        title="1 · Pick an instruction"
        description="Benchmark tasks are from the held-out IFEval test partition; custom mode is free text."
      >
        <div className="filters">
          <button
            type="button"
            className={mode === "benchmark" ? "button" : "button button-ghost"}
            onClick={() => {
              setMode("benchmark");
              reset();
            }}
          >
            Benchmark task
          </button>
          <button
            type="button"
            className={mode === "custom" ? "button" : "button button-ghost"}
            onClick={() => {
              setMode("custom");
              reset();
            }}
          >
            Custom instruction
          </button>
        </div>

        {mode === "benchmark" ? (
          tasks.error ? (
            <Note>{tasks.error}</Note>
          ) : taskList.length === 0 ? (
            <Loading label="Loading benchmark tasks…" />
          ) : (
            <>
              <div className="filters">
                <label className="filter">
                  <span>Task</span>
                  <select
                    value={selected?.id ?? ""}
                    onChange={(event) => {
                      setTaskId(event.target.value);
                      reset();
                    }}
                  >
                    {taskList.map((task) => (
                      <option key={task.id} value={task.id}>
                        {task.id}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <div className="demo-prompt">{selected?.prompt}</div>
            </>
          )
        ) : (
          <label className="filter">
            <span>Your instruction</span>
            <textarea
              className="demo-input"
              rows={3}
              value={customPrompt}
              placeholder="e.g. Answer in exactly 12 words: why is the sky blue?"
              onChange={(event) => setCustomPrompt(event.target.value)}
            />
          </label>
        )}

        <div className="demo-actions">
          <button
            type="button"
            className="button"
            disabled={busy !== ""}
            onClick={handleRoute}
          >
            {busy === "route" ? "Routing…" : "Route only"}
          </button>
          {mode === "benchmark" ? (
            <>
              <button
                type="button"
                className="button button-ghost"
                disabled={busy !== ""}
                onClick={handleCompare}
              >
                {busy === "compare" ? "Running both…" : "Compare fixed vs routed"}
              </button>
              <button
                type="button"
                className="button button-ghost"
                disabled={busy !== ""}
                onClick={handleCompareManual}
              >
                {busy === "compareManual" ? "Comparing manual…" : "Compare manual"}
              </button>
            </>
          ) : (
            <button
              type="button"
              className="button button-ghost"
              disabled={busy !== ""}
              onClick={handleRun}
            >
              {busy === "run" ? "Running…" : "Run routed config"}
            </button>
          )}
          {error ? (
            <p className="note" role="alert">
              {error}
            </p>
          ) : null}
        </div>
      </Section>

      {route ? (
        <Section
          title="2 · Router decision"
          description="Decision tree over instruction-text features only — no reference answer."
        >
          <FieldGrid>
            <Field label="Chosen configuration" value={route.config_id} mono />
            <Field label="Confidence" value={formatNumber(route.confidence, 2)} />
            <Field label="Fallback used" value={route.fallback_used ? "yes" : "no"} />
            <Field label="Features evaluated" value={formatInteger(route.feature_vector.length)} />
          </FieldGrid>
          {route.decision_path.length > 0 ? (
            <div className="table-wrap">
              <table className="table table-compact">
                <thead>
                  <tr>
                    <th scope="col">Step</th>
                    <th scope="col">Feature</th>
                    <th scope="col">Value</th>
                    <th scope="col">Threshold</th>
                    <th scope="col">Branch</th>
                  </tr>
                </thead>
                <tbody>
                  {route.decision_path.map((step, index) => (
                    <tr key={`${step.feature}-${index}`}>
                      <th scope="row">{index + 1}</th>
                      <td className="mono">{step.feature}</td>
                      <td>{step.value}</td>
                      <td>{step.threshold}</td>
                      <td>{step.direction}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Note>Empty decision path — the fallback configuration is used.</Note>
          )}
        </Section>
      ) : null}

      {compare ? (
        <Section
          title="3 · Fixed vs routed (this task)"
          description="Both systems run the same instruction on the demo provider."
        >
          {verdict ? (
            <p className="note">
              <Badge tone={verdict.tone}>{verdict.text}</Badge>
            </p>
          ) : null}
          <div className="table-wrap">
            <table className="table table-compact">
              <thead>
                <tr>
                  <th scope="col">System</th>
                  <th scope="col">Configuration</th>
                  <th scope="col">Constraint check</th>
                  <th scope="col">Latency</th>
                  <th scope="col">Source</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <th scope="row">Fixed (fallback)</th>
                  <td className="mono">{compare.fixed.config_id}</td>
                  <td>
                    {compare.fixed.correct === null
                      ? "n/a"
                      : compare.fixed.correct
                        ? "satisfied"
                        : "not satisfied"}
                  </td>
                  <td>{compare.fixed.latency_ms != null ? `${compare.fixed.latency_ms} ms` : "—"}</td>
                  <td>
                    {compare.fixed.cached ? (
                      <Badge tone="warn">CACHED REPLAY</Badge>
                    ) : (
                      "live"
                    )}
                  </td>
                </tr>
                <tr>
                  <th scope="row">Dynamic (router)</th>
                  <td className="mono">{compare.routing.selected_config}</td>
                  <td>
                    {compare.dynamic.correct === null
                      ? "n/a"
                      : compare.dynamic.correct
                        ? "satisfied"
                        : "not satisfied"}
                  </td>
                  <td>{compare.dynamic.latency_ms != null ? `${compare.dynamic.latency_ms} ms` : "—"}</td>
                  <td>
                    {compare.dynamic.cached ? (
                      <Badge tone="warn">CACHED REPLAY</Badge>
                    ) : (
                      "live"
                    )}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p className="note">
            <strong>Fixed output</strong>
          </p>
          <div className="demo-output">{compare.fixed.output}</div>
          <p className="note">
            <strong>Routed output</strong>
          </p>
          <div className="demo-output">{compare.dynamic.output}</div>
          <Note>
            This is one task. Outcomes are mixed task to task — the aggregate
            over 141 held-out tasks (verdict <strong>INCONCLUSIVE</strong>) is on
            the evidence page.
          </Note>
        </Section>
      ) : null}

      {manualScoreInfo ? (
        <Section
          title="4 · Manual config comparison"
          description="Both systems run the same instruction; scores are deterministic stubs."
        >
          <div className="table-wrap">
            <table className="table table-compact">
              <thead>
                <tr>
                  <th scope="col">System</th>
                  <th scope="col">Configuration</th>
                  <th scope="col">Output</th>
                  <th scope="col">Score</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <th scope="row">Evoagent (dynamic)</th>
                  <td className="mono">{manualScoreInfo.dynamicOutput}</td>
                  <td>{manualScoreInfo.scoreDynamic}</td>
                </tr>
                <tr>
                  <th scope="row">Manual (model default)</th>
                  <td className="mono">{manualScoreInfo.manualOutput}</td>
                  <td>{manualScoreInfo.scoreManual}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p className="note">
            <strong>{manualScoreInfo.better} gave the better config</strong>
          </p>
        </Section>
      ) : null}

      {run ? (
        <Section
          title="3 · Routed output (custom instruction)"
          description="Live generation on the demo provider."
        >
          <FieldGrid>
            <Field label="Configuration" value={run.config_id} mono />
            <Field
              label="Source"
              value={run.cached ? <Badge tone="warn">CACHED REPLAY</Badge> : "live"}
            />
          </FieldGrid>
          <div className="demo-output">{run.output}</div>
          {run.error ? <Note>Error: {run.error}</Note> : null}
        </Section>
      ) : null}
    </>
  );
}
