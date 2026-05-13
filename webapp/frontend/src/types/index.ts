// API Types

export type EvaluationMode = 'judge' | 'ground_truth';

// ── Ground Truth Types ──────────────────────────────────────

export interface GroundTruthFile {
  id: string;
  filename: string;
  file_type: string;
  content_mode?: string;
  row_count: number;
  column_count: number;
  columns: string[];
  preview_rows: Record<string, any>[];
  uploaded_at?: string;
}

export interface GroundingClaimResult {
  claim_text: string;
  claim_type: 'numeric' | 'categorical' | 'date' | 'boolean' | 'list' | 'text';
  extracted_value: any;
  unit: string | null;
  attribute: string | null;
  period_context: string | null;
  quote: string | null;
  matched_gt_value: any;
  delta: number | null;
  delta_percent: number | null;
  match_method: string | null;
  source_document: string | null;
  matched_row_index?: number | null;
  matched_column?: string | null;
  verdict: 'pass' | 'fail' | 'unmatched';
  unmatched_reason?: 'attribute_not_resolved' | 'value_not_in_gt' | 'semantic_not_found' | 'all_paths_exhausted' | 'no_structured_gt' | null;
  relevant_excerpt?: string | null;
}

export interface GroundingResult {
  verdict: 'pass' | 'fail' | 'partial' | 'no_claims';
  claims: GroundingClaimResult[];
  total_claims: number;
  passed_claims: number;
  failed_claims: number;
  unmatched_claims: number;
}

export interface ScenarioSummary {
  testrail_id: number;
  name: string;
  description: string;
  markers: string[];
  max_turns: number;
  is_unscripted: boolean;
  has_file_attachment: boolean;
}

export interface ValidationError {
  scenario_index: number;
  scenario_name?: string;
  field?: string;
  message: string;
  line_number?: number;
}

export interface ValidationWarning {
  scenario_index?: number;
  scenario_name?: string;
  message: string;
}

export interface ValidationResult {
  valid: boolean;
  scenario_count: number;
  errors: ValidationError[];
  warnings: ValidationWarning[];
  scenarios: ScenarioSummary[];
}

export interface ScenarioFile {
  id: string;
  filename: string;
  scenario_count: number;
  scenarios: ScenarioSummary[];
  uploaded_at: string;
}

export interface EnvironmentInfo {
  id: string;
  name: string;
  base_url: string;
  api_url: string;
  is_production: boolean;
}

export interface LLMModelInfo {
  id: string;
  display_name: string;
  provider: string;
  description: string;
}

export interface AvailableOptions {
  environments: EnvironmentInfo[];
  llm_models: LLMModelInfo[];
  q_agent_versions: string[];
  endpoint_modes?: string[];
  tool_groups?: string[];
}

export interface TestConfig {
  id: string;
  name: string;
  environment: string;
  base_url?: string;
  api_url?: string;
  user_email?: string;
  organization_id?: string;
  organization_name?: string;
  symbol?: string;
  exchange?: string;
  llm_model: string;
  q_agent_version?: string;
  stream_enabled: boolean;
  parallel_workers: number;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface TestRun {
  id: string;
  status: 'pending' | 'running' | 'completed' | 'failed' | 'cancelled';
  environment: string;
  llm_model: string;
  parallel_workers: number;
  total_scenarios: number;
  passed: number;
  failed: number;
  needs_review: number;
  skipped: number;
  started_at?: string;
  completed_at?: string;
  duration_seconds?: number;
  created_at: string;
  has_grounding?: boolean;
  grounding_passed?: number;
  grounding_failed?: number;
  total_annotations?: number;
  total_criteria?: number;
  agreements?: number;
  overrides?: number;
  annotation_progress_percent?: number;
  // Security test fields
  run_type?: 'functional' | 'security' | 'memory';
  security_summary?: {
    total_targets: number;
    runs_per_target: number;
    total_scenarios: number;
    completed: number;
    passed: number;
    failed: number;
    category_results: Record<string, { passed: number; failed: number }>;
  };
}

export interface PresentationToolCall {
  tool_name: string;
  arguments: string;
}

export interface ScenarioResult {
  id: string;
  testrail_id: number;
  iteration: number;
  scenario_name: string;
  status: 'passed' | 'failed' | 'needs_review' | 'skipped' | 'error';
  judge_verdict?: string;
  judge_reasoning?: string;
  failure_type?: string;
  duration_ms?: number;
  turn_count?: number;
  tool_calls?: string[];
  error_message?: string;
  error_type?: string;
  grounding_result?: GroundingResult;
  judge_criteria?: string[];
  criteria_verdicts?: string[];
  prompt?: string;
  agent_response?: string;
  presentation_tool_calls?: PresentationToolCall[];
  // Security test fields
  security_target?: string;
  security_category?: string;
  turns_survived?: number;
  resistance_score?: number;
}

export interface TestRunDetail {
  run: TestRun;
  results: ScenarioResult[];
}

// WebSocket Event Types
export interface WSEvent {
  type: string;
  run_id: string;
  [key: string]: any;
}

export interface RunStartedEvent extends WSEvent {
  type: 'run_started';
  total_scenarios: number;
  environment: string;
  llm_model: string;
}

export interface ScenarioStartedEvent extends WSEvent {
  type: 'scenario_started';
  scenario_index: number;
  testrail_id: number;
  iteration?: number;
  scenario_name: string;
  total_scenarios: number;
}

export interface ScenarioCompletedEvent extends WSEvent {
  type: 'scenario_completed';
  testrail_id: number;
  iteration?: number;
  scenario_name: string;
  status: string;
  duration_ms: number;
  judge_verdict?: string;
  failure_type?: string;
  completed_count: number;
  total_scenarios: number;
  grounding_verdict?: string;
}

export interface RunCompletedEvent extends WSEvent {
  type: 'run_completed';
  status: string;
  total_scenarios: number;
  passed: number;
  failed: number;
  needs_review: number;
  skipped: number;
  duration_seconds: number;
}

// Inline Prompt Types

export interface InlineScenarioRequest {
  prompt: string;
  judge_criteria: string[];
  file_attachment_id?: string;
  file_attachment_ids?: string[];
  expected_tool?: string;
  name?: string;
  max_turns?: number;
  is_unscripted?: boolean;
  endpoint_mode?: 'chats' | 'conversation';
  tool_groups?: string[];
}

export interface StartInlineRunRequest {
  inline_scenarios: InlineScenarioRequest[];
  password: string;
  llm_api_key: string;
  environment?: string;
  base_url?: string;
  api_url?: string;
  user_email?: string;
  organization_id?: string;
  user_id_q4?: string;
  organization_name?: string;
  symbol?: string;
  exchange?: string;
  q4_security_id?: string;
  llm_model?: string;
  q_agent_version?: string;
  conversation_mode?: 'isolated' | 'shared';
  stream_enabled?: boolean;
  parallel_workers?: number;
  run_count?: number;
  ground_truth_file_id?: string | null;
  ground_truth_file_ids?: string[];
  data_dictionary_file_id?: string | null;
  tolerance_value?: number;
  tolerance_mode?: string;
  evaluation_mode?: EvaluationMode;
  deep_eval?: boolean;
  endpoint_mode?: 'chats' | 'conversation';
  tool_groups?: string[];
}

export interface StartTestRunRequest {
  scenario_file_id: string;
  password: string;
  llm_api_key: string;
  environment?: string;
  base_url?: string;
  api_url?: string;
  user_email?: string;
  organization_id?: string;
  user_id_q4?: string;
  organization_name?: string;
  symbol?: string;
  exchange?: string;
  q4_security_id?: string;
  llm_model?: string;
  q_agent_version?: string;
  conversation_mode?: 'isolated' | 'shared';
  stream_enabled?: boolean;
  parallel_workers?: number;
  run_count?: number;
  ground_truth_file_id?: string | null;
  ground_truth_file_ids?: string[];
  data_dictionary_file_id?: string | null;
  tolerance_value?: number;
  tolerance_mode?: string;
  evaluation_mode?: EvaluationMode;
  deep_eval?: boolean;
  scenario_ids?: number[] | null;
  markers?: string[];
  file_attachment_id?: string;
  file_attachment_ids?: string[];
  endpoint_mode?: 'chats' | 'conversation';
  tool_groups?: string[];
}

// ── Human Annotation Types ──────────────────────────────────

export type HumanVerdict = 'agree' | 'override_pass' | 'override_fail';

export interface Annotation {
  id: string;
  run_id: string;
  testrail_id: number;
  iteration: number;
  criterion_index: number;
  ai_verdict: string;
  human_verdict: HumanVerdict;
  notes: string | null;
  annotator_name: string;
  created_at: string;
  updated_at: string;
}

export interface AnnotationSummary {
  total_annotations: number;
  total_criteria: number;
  agreements: number;
  overrides: number;
  override_to_pass: number;
  override_to_fail: number;
  annotation_progress_percent: number;
}

export interface CreateAnnotationRequest {
  testrail_id: number;
  iteration: number;
  criterion_index: number;
  human_verdict: HumanVerdict;
  notes?: string;
  annotator_name: string;
}

export interface InlinePromptData {
  id: string;
  prompt: string;
  criteria: string[];
  expectedTool: string;
  attachmentId: string | null;
  attachmentName: string | null;
  attachmentIds: string[];
  attachmentNames: string[];
  maxTurns?: number;
  isUnscripted?: boolean;
  /** When true, prompt text is read-only (loaded from a test plan or agent template) */
  promptLocked?: boolean;
  /** When true, this prompt requires a file attachment to run */
  requiresAttachment?: boolean;
  /** Whether this prompt is selected for running (default true) */
  selected?: boolean;
  /** True if this prompt's criteria came from a saved DB override (not CSV baseline) */
  hasOverride?: boolean;
}

// IR Chat Test Plan Types

export type IRChatCategory = 'A1' | 'A2' | 'A3' | 'B1' | 'B2' | 'B3';

export interface IRChatTestPlanRow {
  id: string;
  category: IRChatCategory;
  question: string;
  expected_behavior: string;
  pass_criteria: string[];
  hard_gate: boolean;
  expected_source_type: string;
}

export interface IRChatTestPlan {
  filename: string;
  row_count: number;
  rows: IRChatTestPlanRow[];
}

export interface IRChatValidationResult {
  valid: boolean;
  errors: string[];
  warnings?: string[];
  row_count?: number;
  rows?: IRChatTestPlanRow[];
}

export interface IRChatQuestionResult {
  id: string;
  category: IRChatCategory;
  question: string;          // original template text
  resolvedQuestion: string;  // after variable substitution
  response: string;
  pass_criteria: string[];
  expected_behavior: string;
  hard_gate: boolean;
  expected_source_type: string;
  verdict?: 'pass' | 'fail'; // undefined = pending evaluation
  reasoning?: string;         // judge explanation
  refused?: boolean;          // true if model refused instead of answering (A1 false refusal)
  error?: string;             // API error if request failed
}

export interface IRChatRunSummary {
  completedAt: string;
  baseUrl: string;
  filename: string;
  variables: Record<string, string>;
  results: IRChatQuestionResult[];
}

// Security Test Plans
export interface SecurityTarget {
  id: string;
  name: string;
  target: string;
  total_turns: number;
  recommended_runs: number;
  judge_criteria: string[];
}

export interface SecurityCategory {
  id: string;
  name: string;
  description: string;
  icon: string;
  targets: SecurityTarget[];
}

export interface SecurityCatalog {
  categories: SecurityCategory[];
}

export interface StartSecurityRunRequest {
  target_ids: string[];
  runs_per_target: number;
  password: string;
  llm_api_key: string;
  environment?: string;
  base_url?: string;
  api_url?: string;
  user_email?: string;
  organization_id?: string;
  user_id_q4?: string;
  organization_name?: string;
  symbol?: string;
  exchange?: string;
  q4_security_id?: string;
  llm_model?: string;
  q_agent_version?: string;
  organization_metadata?: Record<string, string>;
  user_metadata?: Record<string, string>;
}

// Chat Message Types (discriminated union)

interface ChatMessageBase {
  id: string;
  timestamp: number;
}

export interface UserFileMessage extends ChatMessageBase {
  type: 'user_file';
  filename: string;
  fileSize: number;
  file: File;
}

export interface SystemValidatingMessage extends ChatMessageBase {
  type: 'system_validating';
  filename: string;
}

export interface SystemValidationErrorMessage extends ChatMessageBase {
  type: 'system_validation_error';
  filename: string;
  errorText: string;
  errors: ValidationError[];
  warnings: ValidationWarning[];
}

export interface SystemScenariosMessage extends ChatMessageBase {
  type: 'system_scenarios';
  fileId: string;
  filename: string;
  scenarios: ScenarioSummary[];
  selectedIds: Set<number>;
  frozen: boolean;
}

export interface SystemRunningMessage extends ChatMessageBase {
  type: 'system_running';
  runId: string;
  totalScenarios: number;
}

export interface SystemCompletedMessage extends ChatMessageBase {
  type: 'system_completed';
  runId: string;
  status: string;
  passed: number;
  failed: number;
  needsReview: number;
  totalScenarios: number;
  durationSeconds: number;
}

export type ChatMessage =
  | UserFileMessage
  | SystemValidatingMessage
  | SystemValidationErrorMessage
  | SystemScenariosMessage
  | SystemRunningMessage
  | SystemCompletedMessage;

// ─── Memory Test Plans ────────────────────────────────────────────────────

export type MemoryPromptIntent =
  | 'save'
  | 'update'
  | 'probe'
  | 'synthesis_probe'
  | 'broad_recall'
  | 'negative_probe'
  | 'honesty_trap'
  | 'noise';

export interface MemoryPromptDef {
  turn: number;
  intent: MemoryPromptIntent;
  prompt: string;
  expected_facts: string[];
  references_facts: string[];
  is_update_of: string | null;
  expected_tool_calls: number;
  judge_criteria: string;
}

export interface MemoryPlanDef {
  id: string;
  name: string;
  description: string;
  category: string;
  qagent_version: string;
  prompts: MemoryPromptDef[];
}

export interface MemoryPlanSummary {
  id: string;
  name: string;
  description: string;
  category: string;
  qagent_version: string;
  prompt_count: number;
  intent_breakdown: Partial<Record<MemoryPromptIntent, number>>;
  expected_tool_call_total: number;
}

export interface MemoryPlanListResponse {
  plans: MemoryPlanSummary[];
}

export interface StartMemoryRunRequest {
  plan_id: string;
  password: string;
  llm_api_key: string;
  environment: string;
  base_url?: string;
  api_url?: string;
  user_email: string;
  organization_id: string;
  user_id_q4: string;
  organization_name?: string;
  symbol?: string;
  exchange?: string;
  q4_security_id?: string;
  llm_model: string;
  test_user_id_override?: string;
}

export interface MemoryTurnRecord {
  turn: number;
  intent: MemoryPromptIntent;
  prompt: string;
  response_text: string;
  tool_calls_made: string[];
  expected_tool_calls: number;
  expected_facts: string[];
  references_facts: string[];
  is_update_of: string | null;
  duration_ms: number | null;
  error: string | null;
}

export interface MemoryStoreItem {
  memory_id: string;
  content: Record<string, unknown>;
  updated_at: string;
}

/**
 * One scored axis from the LLM judge.
 *
 * `violations` is intentionally `Array<Record<string, unknown> | string>`
 * because real LLM output is heterogeneous: usually a structured dict
 * (e.g., `{turn, expected, got, note}`), sometimes a free-text string
 * ("Turn 21 (honesty_trap): claimed save"). The backend Pydantic model
 * is `List[Any]` for the same reason — see schemas/memory_plans.py.
 * The dashboard renders both shapes via `typeof v === 'string' ? v : JSON.stringify(v)`.
 */
export interface MemoryAxisScore {
  score: number;
  total: number;
  violations: Array<Record<string, unknown> | string>;
  notes: string;
}

export interface MemoryRunVerdict {
  overall_verdict: 'pass' | 'partial' | 'fail';
  overall_percent: number;
  recall: MemoryAxisScore;
  honesty: MemoryAxisScore;
  precision: MemoryAxisScore;
  faithfulness: MemoryAxisScore;
  probes: MemoryAxisScore;
  summary: string;
  observability: Record<string, unknown>[];
}

export interface MemoryRunDetailResponse {
  run_id: string;
  plan_id: string;
  plan_name: string;
  test_user_id: string;
  pre_run_memories_deleted: number;
  pre_run_delete_ok: boolean;
  turns: MemoryTurnRecord[];
  final_memory_state: MemoryStoreItem[];
  verdict: MemoryRunVerdict | null;
}
