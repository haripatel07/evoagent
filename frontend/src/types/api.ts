/**
 * Shared types for every read-only API response.
 *
 * `null` is the contract for "not recorded in the artifact". Renderers must
 * show "Not recorded" for null and must never substitute a default number.
 */

export type NumberOrNull = number | null;
export type StringOrNull = string | null;

export interface TestSuite {
  command: string;
  passed: number;
  warnings: string;
  verified_on: string;
  note: string;
}

export interface StatusNote {
  text: StringOrNull;
  source: StringOrNull;
}

export interface Calls {
  used: NumberOrNull;
  max: NumberOrNull;
  successful: NumberOrNull;
  failed: NumberOrNull;
  retries: NumberOrNull;
  cache_hits: NumberOrNull;
  cache_misses: NumberOrNull;
  budget_exhausted: boolean | null;
  analysis_only: boolean;
}

export interface Fitness {
  best: NumberOrNull;
  final_generation_mean: NumberOrNull;
  mean_over_generations: NumberOrNull;
  mean: NumberOrNull;
}

export interface ProgressionPoint {
  generation: NumberOrNull;
  best_fitness: NumberOrNull;
  average_fitness: NumberOrNull;
  diversity: NumberOrNull;
}

export interface ProgressionSeries {
  series: string;
  points: ProgressionPoint[];
}

export interface DiversityRow {
  generation: NumberOrNull;
  diversity: NumberOrNull;
  diversity_population_size: NumberOrNull;
  preservation_triggered: boolean | null;
  immigrant_count: NumberOrNull;
}

export interface Lineage {
  recorded?: boolean;
  total_records?: NumberOrNull;
  origin_counts?: Record<string, number>;
  immigrant_events?: NumberOrNull;
  crossover_origin_records?: NumberOrNull;
  parent_count_histogram?: Record<string, number>;
  per_generation?: unknown[];
}

export interface Latency {
  count?: NumberOrNull;
  mean_ms?: NumberOrNull;
  median_ms?: NumberOrNull;
  p95_ms?: NumberOrNull;
  max_ms?: NumberOrNull;
  total_ms?: NumberOrNull;
}

export interface Tokens {
  available?: boolean;
  prompt_tokens?: NumberOrNull;
  completion_tokens?: NumberOrNull;
  total_tokens?: NumberOrNull;
  unavailable_reason?: StringOrNull;
}

export interface Authorization {
  granted: boolean | null;
  batch: StringOrNull;
  session_date: StringOrNull;
  requirement: StringOrNull;
  research_question: StringOrNull;
  confirmation_string: StringOrNull;
  batch_ceiling: NumberOrNull;
}

export interface Robustness {
  raw_fitness?: NumberOrNull[];
  mean?: NumberOrNull;
  stdev?: NumberOrNull;
  robustness_R?: NumberOrNull;
  per_task_consistency?: NumberOrNull;
  per_task_scores?: Record<string, NumberOrNull[]>;
}

export interface ExperimentSummary {
  id: string;
  experiment: string;
  display_label: string;
  arm_id: StringOrNull;
  batch: StringOrNull;
  status: string;
  model: StringOrNull;
  endpoint: StringOrNull;
  task_set: StringOrNull;
  task_count: NumberOrNull;
  seed: NumberOrNull;
  generations: NumberOrNull;
  population: NumberOrNull;
  comparison_group: string;
  analysis_only: boolean;
  artifact_path: string;
  timestamp: StringOrNull;
  calls: Calls | null;
  fitness: Fitness | null;
  fitness_sources: Record<string, string> | null;
  status_note: StatusNote;
}

export interface ExperimentDetail extends ExperimentSummary {
  read_only: boolean;
  available: boolean;
  experiment_id: StringOrNull;
  benchmark_path: StringOrNull;
  tournament_size: NumberOrNull;
  mutation_rate: NumberOrNull;
  elite_count: NumberOrNull;
  crossover: boolean | null;
  diversity_preservation: boolean | null;
  frozen_genes: unknown;
  configuration: Record<string, unknown> | null;
  populations: Record<string, { overall_mean_score: number; generation?: number; label?: string }> | null;
  fitness_sources: Record<string, string> | null;
  progression: ProgressionSeries[];
  diversity: DiversityRow[] | null;
  lineage: Lineage | null;
  latency: Latency | null;
  tokens: Tokens | null;
  authorization: Authorization | null;
  robustness: Robustness | null;
  llm_guided_mutation: Record<string, unknown> | null;
  per_category: Record<string, { task_count?: number; mean_score?: number }> | null;
  notes: string[] | null;
  limitations: string[] | null;
}

export interface Summary {
  project: string;
  title: string;
  read_only: boolean;
  research_status: string;
  completed_artifacts: number;
  total_artifacts: number;
  completed_experiments: number;
  distinct_experiments: string[];
  blocked_experiments: string[];
  blocked_count: number;
  unanswered_rqs: { id: string; question: string; status_label: string }[];
  unanswered_rq_count: number;
  blocked_rq_count: number;
  total_provider_calls_e0_e15: number;
  models: string[];
  endpoints: string[];
  endpoint_policy: string;
  task_sets: string[];
  test_suite: TestSuite;
  limitations_headline: string[];
  sources: Record<string, string>;
}

export type RqStatus =
  | "answered_not_demonstrated"
  | "unanswered"
  | "answered_descriptive"
  | "blocked";

export interface Measurement {
  label: string;
  artifact_path: StringOrNull;
  value: unknown;
  field: string;
}

export interface TriggerEvidenceRow {
  artifact_id: string;
  artifact_path: string;
  experiment: string;
  seed: NumberOrNull;
  arm: string;
  diversity_by_generation: NumberOrNull[];
  preservation_triggered: (boolean | null)[];
  immigrant_events: number;
  trigger_condition: string;
  triggered: boolean;
}

export interface AblationEvidenceRow {
  artifact_id: string;
  artifact_path: string;
  arm_label: StringOrNull;
  best_fitness: NumberOrNull;
  final_generation_mean: NumberOrNull;
  mean_over_generations: NumberOrNull;
  calls_used: NumberOrNull;
  calls_max: NumberOrNull;
}

export interface ResearchQuestion {
  id: string;
  question: string;
  status: RqStatus;
  status_label: string;
  evidence_experiments: string[];
  conclusion: string;
  limitations: string[];
  source: string;
  measurements: Measurement[];
  trigger_evidence: TriggerEvidenceRow[] | null;
  ablation_evidence: AblationEvidenceRow[] | null;
}

export interface ResearchQuestionsResponse {
  read_only: boolean;
  count: number;
  questions: ResearchQuestion[];
  source: string;
}

export interface InventoryEntry {
  id: string;
  path?: string;
  paths?: string[];
  type?: string;
  status?: string;
  batch?: string;
  authorization_sheet?: string;
  calls?: NumberOrNull;
  model?: StringOrNull;
  tasks?: StringOrNull;
  notes?: StringOrNull;
  paths_exist: boolean | null;
}

export interface HistoricalArtifact {
  id: string;
  path: string;
  status: string;
  kind: string;
  keys: string[];
}

export interface EvidenceResponse {
  read_only: boolean;
  generated: StringOrNull;
  totals: Record<string, unknown> | null;
  inventory: InventoryEntry[];
  historical_artifacts: HistoricalArtifact[];
  experiment_artifacts: {
    id: string;
    experiment: string;
    artifact_path: string;
    status: string;
    calls_used: NumberOrNull;
    model: StringOrNull;
    task_set: StringOrNull;
  }[];
  key_measured_results: Record<string, unknown>;
  audit_documents: string[];
  protected_artifacts_note: string;
}

export interface Limitation {
  category: string;
  title: string;
  detail: string;
  source: string;
}

export interface LimitationsResponse {
  read_only: boolean;
  count: number;
  limitations: Limitation[];
  full_list: string;
}

export interface SystemResponse {
  read_only: boolean;
  name: string;
  version: string;
  architecture: string[];
  execution_model: Record<string, string>;
  dashboard: Record<string, unknown>;
  test_suite: TestSuite;
  reproducibility: { action: string; command: string }[];
  model: string;
  endpoint: string;
}
