/** Shared TypeScript contracts matching the stateless Dataloom FastAPI backend. */

export type ColumnType =
  | "text"
  | "number"
  | "currency"
  | "date"
  | "url"
  | "list"
  | "boolean";

export type TaskStatus =
  | "planning"
  | "awaiting_approval"
  | "running"
  | "paused"
  | "completed"
  | "stopped"
  | "failed";

export type BlockerType = "none" | "captcha" | "login_wall" | "paywall" | "rate_limit";
export type PageKind = "home" | "search" | "listing" | "detail" | "irrelevant" | "unknown";
export type ActionType =
  | "search"
  | "click"
  | "navigate"
  | "batch_navigate"
  | "paginate"
  | "scroll"
  | "pause_for_user"
  | "finish";

export type ExportFormat = "xlsx" | "csv" | "json";

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  ai_provider: "mock" | "gemini";
  mock_mode: boolean;
  auth_mode: string;
  storage_mode: string;
}

export interface ColumnSchema {
  key: string;
  label: string;
  type: ColumnType;
  description: string;
  required: boolean;
  sheet_name: string;
}

export interface DatasetSchema {
  dataset_name: string;
  primary_sheet: string;
  columns: ColumnSchema[];
  related_sheets: string[];
}

export interface ResearchStepPlan {
  step_number: number;
  action: string;
  description: string;
}

export interface ResearchPlan {
  objective_summary: string;
  target_entity: string;
  topic_keywords: string[];
  inclusion_criteria: string[];
  exclusion_criteria: string[];
  suggested_search_queries: string[];
  strategy: "site_search" | "category_navigation" | "direct_listing" | "single_page";
  steps: ResearchStepPlan[];
}

export interface InteractiveElement {
  handle: string;
  tag: string;
  role: string;
  text: string;
  href?: string | null;
  input_type?: string | null;
  placeholder?: string | null;
  aria_label?: string | null;
  section: "header" | "nav" | "main" | "sidebar" | "footer" | "unknown";
  snippet: string;
  image_url?: string | null;
}

export interface PageSnapshot {
  url: string;
  domain: string;
  title: string;
  meta_description: string;
  image_url?: string | null;
  page_hint: PageKind;
  search_inputs: InteractiveElement[];
  navigation_links: InteractiveElement[];
  candidate_links: InteractiveElement[];
  pagination_controls: InteractiveElement[];
  main_text: string;
  structured_blocks: Record<string, string>[];
  table_rows?: Record<string, string>[];
  has_infinite_scroll: boolean;
  detected_blocker: BlockerType;
}

export interface NextAction {
  action_type: ActionType;
  target_handle?: string | null;
  target_url?: string | null;
  batch_urls?: string[];
  listing_urls?: string[];
  query?: string | null;
  reason: string;
  requires_confirmation: boolean;
  prefer_live_tab?: boolean;
}

export interface ExtractedRecord {
  id: string;
  sheet_name: string;
  entity_key: string;
  data: Record<string, unknown>;
  raw_data: Record<string, unknown>;
  source_urls: string[];
  image_url?: string | null;
  missing_fields: string[];
  validation_warnings: string[];
  extracted_at: string;
}

export interface TaskLimits {
  max_pages?: number | null;
  max_duration_seconds?: number | null;
  polite_delay_ms?: number;
}

export interface TaskStats {
  pages_visited: number;
  relevant_found: number;
  records_extracted: number;
  pages_skipped: number;
  pages_failed: number;
  queued_pages: number;
  ai_calls_used: number;
  blueprint_hits: number;
  blueprint_active: boolean;
  limit_reached: boolean;
  more_results_may_exist: boolean;
}

export interface StepBatchItem {
  page?: PageSnapshot;
  requested_url?: string;
  page_error?: string;
  failed_url?: string;
}

export interface AIDisclosure {
  provider: "mock" | "gemini";
  is_mock_mode: boolean;
  external_ai_used: boolean;
  message: string;
}

export interface TaskSessionState {
  id: string;
  objective: string;
  domain: string;
  start_url: string;
  status: TaskStatus;
  current_url: string;
  research_plan: ResearchPlan;
  schema_def: DatasetSchema;
  limits: TaskLimits;
  stats: TaskStats;
  ai_disclosure: AIDisclosure;
  records: ExtractedRecord[];
  errors: string[];
  notice?: string | null;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
}

export interface StepResearchResponse {
  task: TaskSessionState;
  next_action: NextAction;
}

export interface ActiveTabInfo {
  tabId: number;
  url: string;
  domain: string;
  title: string;
}

/** Messages exchanged between Side Panel <-> Background <-> Content Script */
export type ExtensionMessage =
  | { type: "GET_ACTIVE_TAB_INFO" }
  | { type: "CAPTURE_ACTIVE_PAGE" }
  | { type: "START_RESEARCH_LOOP"; taskId: string; firstAction: NextAction }
  | { type: "RESUME_RESEARCH_LOOP"; taskId: string; nextAction: NextAction }
  | { type: "PAUSE_RESEARCH_LOOP"; taskId: string }
  | { type: "STOP_RESEARCH_LOOP"; taskId: string }
  | { type: "CONTENT_CAPTURE_SNAPSHOT" }
  | { type: "CONTENT_FAST_FETCH"; url: string; expectListing?: boolean }
  | { type: "CONTENT_FAST_FETCH_BATCH"; urls: string[]; listingUrls?: string[] }
  | { type: "CONTENT_EXECUTE_ACTION"; action: NextAction }
  | { type: "TASK_STATE_UPDATED"; task: TaskSessionState; lastAction?: NextAction }
  | { type: "LOOP_ERROR"; message: string };
