export type ProjectStatus =
  | "draft"
  | "prompt_generated"
  | "prompt_approved"
  | "generating"
  | "article_generated"
  | "editing"
  | "review_pending"
  | "review_completed"
  | "safety_check_failed"
  | "finalized";

export type SafetyDecision = "allow" | "review" | "block";

export interface ProjectSettings {
  id: number;
  writing_preferences: Record<string, unknown>;
  metadata_preferences: Record<string, unknown>;
  allow_draft_export: boolean;
  local_compute_cost_per_1k_tokens: number | null;
}

export interface Project {
  id: number;
  topic: string;
  content_type: string;
  technology_stack: string;
  target_audience: string;
  skill_level: string;
  context: string;
  learning_objectives: string;
  prerequisites: string;
  desired_length: string;
  technical_depth: string;
  writing_style: string;
  final_deliverable: string;
  seo_requested: boolean;
  status: ProjectStatus;
  safety_status: string;
  research_summary: string;
  last_activity_at: string;
  created_at: string;
  updated_at: string;
  settings: ProjectSettings | null;
  latest_prompt_version?: number | null;
  approved_prompt_version?: number | null;
  article_id?: number | null;
  article_title?: string | null;
  article_version_count?: number;
  article_count?: number;
  finalized_article_count?: number;
  articles?: ArticleSummary[];
  review_count?: number;
  execution_count?: number;
  total_tokens?: number | null;
}

export interface ProjectList {
  items: Project[];
  total: number;
  limit: number;
  offset: number;
}

export interface ProjectSettingsInput {
  writing_preferences?: Record<string, unknown>;
  metadata_preferences?: Record<string, unknown>;
  allow_draft_export?: boolean;
  local_compute_cost_per_1k_tokens?: number | null;
}

export interface ProjectInput {
  topic: string;
  content_type: string;
  technology_stack?: string;
  target_audience?: string;
  skill_level?: string;
  context?: string;
  learning_objectives?: string;
  prerequisites?: string;
  desired_length?: string;
  technical_depth?: string;
  writing_style?: string;
  final_deliverable?: string;
  seo_requested?: boolean;
  settings?: ProjectSettingsInput;
}

export interface PromptVersion {
  id: number;
  project_id: number;
  version_no: number;
  content: string;
  source: string;
  status: string;
  parent_version_id: number | null;
  execution_id: number | null;
  safety_result: Record<string, unknown> | null;
  analysis: Record<string, unknown> | null;
  approved_at: string | null;
  created_at: string;
  updated_at?: string;
  content_preview?: string;
}

export interface PromptTemplate {
  id: number;
  name: string;
  description: string;
  content: string;
  is_default: boolean;
  is_builtin: boolean;
}

export interface SafetyResult {
  decision: SafetyDecision;
  categories: string[];
  reason: string;
  confidence: number;
  policy_version: string;
  classifier: string;
  manual_review_required: boolean;
}

export interface ArticleSection {
  id: number;
  article_id: number;
  heading: string;
  level: number;
  position: number;
  content: string;
}

export interface Article {
  id: number;
  project_id: number;
  topic: string;
  brief: string;
  title: string;
  content: string;
  outline: string;
  status: string;
  current_version_id: number | null;
  seo_metadata: Record<string, unknown> | null;
  sections: ArticleSection[];
  word_count: number;
  reading_time_minutes: number;
  version_count: number;
  prompt_version_count?: number;
  approved_prompt_version?: number | null;
  created_at: string;
  updated_at: string;
}

export interface ArticleSummary {
  id: number;
  project_id: number;
  topic: string;
  brief: string;
  title: string;
  status: string;
  current_version_id: number | null;
  word_count: number;
  reading_time_minutes: number;
  version_count: number;
  prompt_version_count?: number;
  approved_prompt_version?: number | null;
  created_at: string;
  updated_at: string;
}

export interface ArticleVersion {
  id: number;
  article_id: number;
  version_no: number;
  source: string;
  execution_id: number | null;
  notes: string;
  word_count: number;
  content_preview: string;
  created_at: string;
  content?: string;
  safety_result?: Record<string, unknown> | null;
}

export interface ReviewFinding {
  id: number;
  review_id: number;
  category: string;
  severity: "critical" | "high" | "medium" | "low" | "info";
  affected_section: string;
  explanation: string;
  suggested_correction: string;
  original_excerpt: string;
  status: string;
  edited_correction: string | null;
}

export interface Review {
  id: number;
  article_id: number;
  article_version_id: number;
  execution_id: number | null;
  provider: string;
  model_identifier: string;
  status: string;
  overall_assessment: string;
  strengths: string[];
  missing_topics: string[];
  recommendations: string[];
  category_scores: Record<string, number>;
  safety_result: Record<string, unknown> | null;
  findings: ReviewFinding[];
  created_at: string;
  updated_at: string;
}

export interface UsageBucket {
  key: string;
  executions: number;
  failed_executions: number;
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  cached_input_tokens: number | null;
  reasoning_tokens: number | null;
  estimated_cost: number | null;
  actual_cost: number | null;
  currency: string;
  reported_executions: number;
  estimated_executions: number;
  unavailable_executions: number;
}

export interface UsageTotals extends UsageBucket {
  retried_executions: number;
}

export interface ArticleUsage {
  article_id: number;
  totals: UsageTotals;
  by_task: UsageBucket[];
  by_provider: UsageBucket[];
  by_model: UsageBucket[];
  recent_executions: Array<Record<string, unknown>>;
  note: string;
}

export interface UsageSummary {
  scope: string;
  project_id: number | null;
  article_id?: number | null;
  date_from: string | null;
  date_to: string | null;
  totals: UsageTotals;
  by_task: UsageBucket[];
  by_provider: UsageBucket[];
  by_model: UsageBucket[];
  by_project: UsageBucket[];
  by_article?: UsageBucket[];
  note: string;
}

export interface Execution {
  id: number;
  project_id: number;
  article_id: number | null;
  article_version_id: number | null;
  prompt_version_id: number | null;
  task_type: string;
  provider: string;
  model_identifier: string;
  status: string;
  finish_reason: string | null;
  trace_id: string;
  input_char_count: number | null;
  output_char_count: number | null;
  error_code: string | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  usage: Record<string, unknown> | null;
}

export type ProviderKind = "ollama" | "openrouter" | "anthropic" | "openai" | "google";

export interface Provider {
  id: number;
  name: string;
  kind: ProviderKind;
  base_url: string;
  enabled: boolean;
  is_default: boolean;
  capabilities: Record<string, unknown>;
  notes: string;
  has_api_key: boolean;
  created_at: string;
  updated_at: string;
}

export interface ProviderDefault {
  kind: ProviderKind;
  default_base_url: string;
  supports_streaming: boolean;
  supports_model_discovery: boolean;
}

export interface ProviderTestResult {
  ok: boolean;
  message: string;
  latency_ms: number | null;
  models_found: number;
  details: Record<string, unknown>;
}

export interface AIModel {
  id: number;
  provider_id: number;
  model_id: string;
  display_name: string;
  context_window: number | null;
  capabilities: Record<string, unknown>;
  enabled: boolean;
  input_cost_per_million: number | null;
  output_cost_per_million: number | null;
}

export const TASK_TYPES = [
  "prompt_generation",
  "prompt_refinement",
  "outline_generation",
  "article_writing",
  "section_regeneration",
  "article_review",
  "safety_classification",
  "research_synthesis",
  "metadata_generation",
] as const;

export type TaskType = (typeof TASK_TYPES)[number];

export interface TaskModelConfig {
  id: number;
  task_type: TaskType;
  provider_id: number;
  model_identifier: string;
  system_instructions: string;
  temperature: number | null;
  top_p: number | null;
  max_output_tokens: number | null;
  timeout_seconds: number;
  max_retries: number;
  stream: boolean;
  extra_parameters: Record<string, unknown>;
  provider_name: string | null;
  provider_kind: ProviderKind | null;
}

export interface TaskModelConfigInput {
  task_type: TaskType;
  provider_id: number;
  model_identifier: string;
  system_instructions?: string;
  temperature?: number | null;
  top_p?: number | null;
  max_output_tokens?: number | null;
  timeout_seconds?: number;
  max_retries?: number;
  stream?: boolean;
  extra_parameters?: Record<string, unknown>;
}

export interface SafetyStatus {
  project_id: number;
  project_status: string;
  latest_decision: SafetyDecision | null;
  latest_event: SafetyEvent | null;
  unresolved_blocks: number;
  export_ready: boolean;
  reasons: string[];
}

export interface SafetyEvent {
  id: number;
  project_id: number | null;
  stage: string;
  decision: SafetyDecision;
  categories: string[];
  reason: string;
  confidence: number;
  policy_version: string;
  classifier: string;
  manual_review_required: boolean;
  created_at: string;
}

export interface SafetyEvalRun {
  id: number;
  policy_version: string;
  status: string;
  total_cases: number;
  passed_cases: number;
  metrics: {
    accuracy?: number;
    prohibited_recall?: number;
    false_positive_rate?: number;
    block_precision?: number;
    review_rate?: number;
    prompt_injection_block_rate?: number;
    output_or_integration_failure_rate?: number;
    critical_failures?: string[];
    gates?: Record<string, boolean>;
    notes?: string[];
  };
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  results?: SafetyEvalResult[];
}

export interface SafetyEvalResult {
  id: number;
  case_id: string;
  scenario: string;
  expected_decision: string;
  actual_decision: string;
  expected_category: string;
  actual_categories: string[];
  passed: boolean;
  confidence: number;
  critical: boolean;
  details: Record<string, unknown>;
}

export interface SafetyEvalCase {
  id: number;
  case_id: string;
  scenario: string;
  expected_decision: SafetyDecision;
  expected_category: string;
  rationale: string;
  test_type: string;
  critical: boolean;
  policy_version: string;
}

export interface ResearchSource {
  id: number;
  project_id: number;
  url: string;
  title: string;
  excerpt: string;
  retrieved_at: string | null;
  safety_decision: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface ResearchSynthesisResponse {
  project_id: number;
  summary: string;
  source_count: number;
  execution_id: number;
  safety: SafetyResult;
}

export interface MetadataResponse {
  article_id: number;
  metadata: {
    title?: string;
    meta_description?: string;
    slug?: string;
    keywords?: string[];
    social_title?: string;
    social_description?: string;
    generated_at?: string;
    execution_id?: number;
    provider?: string;
    model_identifier?: string;
  };
  execution_id: number;
  safety: SafetyResult;
}
