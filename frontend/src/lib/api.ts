import type {
  CaseStudyResponse,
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
