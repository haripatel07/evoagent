import type {
  CaseStudyResponse,
  DemoCompareResult,
  DemoHealth,
  DemoRouteResult,
  DemoRunResult,
  DemoTask,
  EvidenceResponse,
  ExperimentDetail,
  ExperimentSummary,
  LimitationsResponse,
  ResearchQuestionsResponse,
  RouterResponse,
  Summary,
  SystemResponse,
} from "../types/api";

/**
 * All data comes from the local read-only API. There is no second data source,
 * nothing is hard-coded here, and no request ever writes to the server.
 *
 * In development the Vite proxy forwards /api to the Python server, so a plain
 * relative base works for both `npm run dev` and the bundled production build
 * served by the Python server itself.
 */
const API_BASE = "/api";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function getJson<T>(path: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: "GET",
      headers: { Accept: "application/json" },
    });
  } catch (cause) {
    throw new ApiError(
      0,
      `Cannot reach the local dashboard API. Start it with: python -m evoagent.dashboard.api_server (${
        cause instanceof Error ? cause.message : String(cause)
      })`,
    );
  }
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const body = (await response.json()) as { error?: string };
      if (body?.error) detail = body.error;
    } catch {
      /* response was not JSON; keep the status text */
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

export const api = {
  health: () => getJson<{ status: string; read_only: boolean; version: string }>("/health"),
  summary: () => getJson<Summary>("/summary"),
  experiments: async () =>
    (await getJson<{ experiments: ExperimentSummary[]; count: number }>("/experiments"))
      .experiments,
  experiment: (id: string) =>
    getJson<ExperimentDetail>(`/experiments/${encodeURIComponent(id)}`),
  researchQuestions: () => getJson<ResearchQuestionsResponse>("/research-questions"),
  evidence: () => getJson<EvidenceResponse>("/evidence"),
  limitations: () => getJson<LimitationsResponse>("/limitations"),
  caseStudy: () => getJson<CaseStudyResponse>("/case-study"),
  router: () => getJson<RouterResponse>("/router"),
  system: () => getJson<SystemResponse>("/system"),
};

/**
 * The live demo is a **separate server** (port 8770), so the dashboard API
 * above stays read-only and GET-only: only this client ever issues a POST, and
 * it posts to the demo process, never to the evidence dashboard.
 */
const DEMO_BASE = `http://${
  typeof window !== "undefined" ? window.location.hostname : "localhost"
}:8770`;

async function demoJson<T>(path: string, body?: unknown): Promise<T> {
  const init: RequestInit =
    body === undefined
      ? { method: "GET", headers: { Accept: "application/json" } }
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify(body),
        };
  let response: Response;
  try {
    response = await fetch(`${DEMO_BASE}/api/${path}`, init);
  } catch (cause) {
    throw new ApiError(
      0,
      `Cannot reach the live demo server (port 8770). Start both servers with ./scripts/demo_review3.sh (${
        cause instanceof Error ? cause.message : String(cause)
      })`,
    );
  }
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const payload = (await response.json()) as { error?: string };
      if (payload?.error) detail = payload.error;
    } catch {
      /* not JSON; keep the status */
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

export const demoApi = {
  health: () => demoJson<DemoHealth>("health"),
  tasks: async () => (await demoJson<{ tasks: DemoTask[] }>("tasks")).tasks,
  route: (body: { task_id?: string; prompt?: string }) =>
    demoJson<DemoRouteResult>("route", body),
  run: (body: { task_id?: string; prompt?: string; config_id: string }) =>
    demoJson<DemoRunResult>("run", body),
  compare: (body: { task_id: string; mode: string }) =>
    demoJson<DemoCompareResult>("compare", body),
};
