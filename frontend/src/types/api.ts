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
  /**
   * Present only on an attempt that never completed. It records the
   * generations actually finished before the run stopped; it is never a
   * substitute for `fitness`, which stays null for such an artifact.
   */
  partial: {
    generations_completed?: number;
    fitness_progression?: {
      generation: number;
      best_fitness?: number;
      average_fitness?: number;
      diversity?: number;
    }[];
  } | null;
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

/** Explicit, non-overlapping provider-call scopes (see provider_calls.reconciliation). */
export interface ProviderCalls {
  e0_e15: number;
  e16_completed_arm: number;
  e16_incomplete_arm: number;
  e16_total: number;
  total: number;
  scope_note: string;
  reconciliation: string;
}

export interface RqBrief {
  id: string;
  question: string;
  status_label: string;
}

export interface Summary {
  project: string;
  title: string;
  read_only: boolean;
  research_status: string;
  completed_artifacts: number;
  total_artifacts: number;
  incomplete_artifacts: number;
  completed_experiments: number;
  distinct_experiments: string[];
  incomplete_experiments: string[];
  incomplete_count: number;
  /** Nothing is blocked from running; this is always empty. */
  blocked_experiments: string[];
  blocked_count: number;
  unanswered_rqs: RqBrief[];
  unanswered_rq_count: number;
  blocked_rqs: RqBrief[];
  blocked_rq_count: number;
  provider_calls: ProviderCalls;
  /** Correctly scoped to E0-E15 only. */
  total_provider_calls_e0_e15: number;
  total_provider_calls: number;
  models: string[];
  /** Models used by completed artifacts only. */
  completed_models: string[];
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
  /** Frozen snapshot the inventory was generated with; not current status. */
  totals: Record<string, unknown> | null;
  totals_note: StringOrNull;
  /** Recomputed from the artifacts at request time. */
  live_totals: {
    computed_from: string;
    total_artifacts: number;
    completed_artifacts: number;
    incomplete_artifacts: number;
    provider_calls_e0_e15: number;
    provider_calls_e16: number;
    provider_calls_total: number;
    e16_status: string;
  } | null;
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
  key_measured_results_note: StringOrNull;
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

export interface CaseStudyPilotArm {
  n_tasks: number | null;
  mean_score: number | null;
  strict_all_correct: number | null;
  execution_failures: number | null;
}

export interface CaseStudyPilot {
  available: boolean;
  source: string;
  message?: string;
  model?: string | null;
  started_at?: string | null;
  finished_at?: string | null;
  ifeval?: { naive: CaseStudyPilotArm | null; cot: CaseStudyPilotArm | null };
  gsm8k?: { naive: CaseStudyPilotArm | null; cot: CaseStudyPilotArm | null };
}

export interface CaseStudyGeneration {
  generation: number | null;
  best_fitness: number | null;
  average_fitness: number | null;
  diversity: number | null;
  best_genome: Record<string, unknown> | null;
}

export interface CaseStudyEvolution {
  available: boolean;
  source: string;
  message?: string;
  seed?: number;
  stopped_early?: boolean | null;
  generations?: CaseStudyGeneration[];
  max_best_fitness?: number | null;
  interpretation?: string;
}

export interface CaseStudyProtocol {
  available: boolean;
  source: string;
  message?: string;
  parameters?: Record<string, string | number | boolean | null>;
}

export interface CaseStudyArmStatus {
  seed: number;
  arm: string;
  status: string;
  provider_calls: number | null;
  best_fitness?: number | null;
  completed_evaluations?: number | null;
  directory: string;
  source: string;
}

export interface CaseStudyRootCause {
  title: string;
  detail: string;
}

export interface CaseStudyClaim {
  tier: string;
  claim: string;
  status: string;
}

export interface CaseStudyResponse {
  read_only: boolean;
  status: string;
  documented_in: string;
  total_provider_calls: number;
  pilot: CaseStudyPilot;
  evolution: CaseStudyEvolution;
  protocol: CaseStudyProtocol;
  arms: CaseStudyArmStatus[];
  root_causes: CaseStudyRootCause[];
  claims: CaseStudyClaim[];
}

/** Live demo server (separate process, port 8770 — not evidence). */

export interface DemoHealth {
  status: string;
  model: string;
  router_loaded: boolean;
  fallback_config_id: string;
  config_count: number;
}

export interface DemoTask {
  id: string;
  prompt: string;
}

export interface DemoDecisionStep {
  feature: string;
  threshold: number;
  value: number;
  direction: string;
}

export interface DemoRouteResult {
  config_id: string;
  confidence: number;
  decision_path: DemoDecisionStep[];
  feature_vector: number[];
  fallback_used: boolean;
}

export interface DemoRunResult {
  config_id: string;
  output: string;
  score: number | null;
  correct: boolean | null;
  success?: boolean;
  latency_ms?: number;
  cached: boolean;
  error: string | null;
}

export interface DemoCompareResult {
  mode: string;
  fixed: DemoRunResult;
  dynamic: DemoRunResult;
  routing: {
    selected_config: string;
    confidence: number;
    decision_path: DemoDecisionStep[];
    feature_vector: number[];
    fallback_used: boolean;
  };
  verdict: "fixed" | "dynamic" | "tie" | "both_wrong" | null;
}

export interface RouterSplit {
  available: boolean;
  source: string;
  message?: string;
  seed?: number | null;
  total_tasks?: number | null;
  label?: string | null;
  hash?: string | null;
  created_at?: string | null;
  partitions?: Record<string, number | null>;
}

export interface RouterPool {
  available: boolean;
  source: string;
  message?: string;
  candidate_count?: number;
  selected_config_ids?: string[];
  selected_count?: number;
  selection_rationale?: string | null;
}

export interface RouterTree {
  available: boolean;
  source: string;
  message?: string;
  class_names?: string[] | null;
  fallback_config_id?: string | null;
  feature_count?: number;
  max_depth?: number | null;
  min_samples_leaf?: number | null;
  n_samples_train?: number | null;
}

export interface RouterReportBlock {
  available: boolean;
  source: string;
  message?: string;
  fixed_accuracy?: number | null;
  dynamic_accuracy?: number | null;
  random_accuracy?: number | null;
  oracle_accuracy?: number | null;
  bootstrap_ci?: [number | null, number | null] | null;
  mcnemar_p_value?: number | null;
  win_loss_tie?: [number, number, number] | null;
  best_fixed_id?: string | null;
  total_calls?: number | null;
  n_test_tasks?: number | null;
}

export interface RouterExecuted {
  available: boolean;
  source: string;
  message?: string;
  design?: string | null;
  provider?: string | null;
  model?: string | null;
  base_url?: string | null;
  dev_partition?: string | null;
  dev_samples?: number | null;
  dev_limit?: number | null;
  test_samples?: number | null;
  amendment?: string | null;
  provider_amendment?: string | null;
  config_ids?: string[] | null;
}

export interface RouterPlan {
  feature: string;
  documented_in: string;
  domain: string;
  claim: string;
  split: {
    search: number;
    dev: number;
    test: number;
    seed: number;
    label: string;
  };
  provider: {
    track: string;
    endpoint: string;
    model: string;
    temperature: number;
    max_tokens: number;
  };
  router: {
    type: string;
    max_depth: number;
    min_samples_leaf: number;
    features_from: string;
  };
  configs: {
    prompt_templates: number;
    strategy_combinations: number;
    candidates: number;
    finalists: number;
  };
  statistics: string[];
  demo: { track: string; provider: string; model: string; note: string };
}

export interface RouterResponse {
  read_only: boolean;
  status: string;
  decision: string;
  documented_in: string;
  authorization: string;
  plan: RouterPlan;
  executed: RouterExecuted;
  split: RouterSplit;
  pool: RouterPool;
  router: RouterTree;
  report: RouterReportBlock;
  test_suite: TestSuite;
}
