export type Role = "user" | "admin";
export type DocStatus =
  | "pending"
  | "processing"
  | "ready"
  | "failed"
  | "needs_review";

export interface UserIdentity {
  id: string;
  provider: string;
  email: string;
  created_at: string;
}

export interface User {
  id: string;
  email: string;
  full_name: string | null;
  role: Role;
  is_active: boolean;
  created_at: string;
  auth_provider?: string;
  has_password?: boolean;
  linked_providers?: string[];
  identities?: UserIdentity[];
}

export interface OAuthProvider {
  id: string;
  name: string;
  enabled: boolean;
  start_url: string;
}

export interface Project {
  id: string;
  name: string;
  description: string | null;
  owner_id: string;
  created_at: string;
  document_count: number;
  member_count: number;
  is_owner: boolean;
}

export interface ProjectMember {
  user_id: string;
  email: string;
  full_name: string | null;
  role: string;
  created_at: string;
}

export interface Document {
  id: string;
  filename: string;
  file_type: "pdf" | "docx" | "xlsx" | "txt";
  size_bytes: number;
  status: DocStatus;
  error: string | null;
  page_count: number;
  chunk_count: number;
  project_id: string | null;
  project_name: string | null;
  version: number;
  is_current: boolean;
  used_ocr: boolean;
  security_reviewed: boolean;
  finding_count: number;
  summary?: string | null;
  summary_focus?: string | null;
  tags?: string[];
  job_id?: string | null;
  created_at: string;
  processed_at: string | null;
}

export interface JobProgress {
  id: string;
  kind: string;
  status: "queued" | "running" | "done" | "failed";
  progress: number;
  message: string;
  document_id: string | null;
  error: string | null;
  cancel_requested?: boolean;
  created_at: string;
  finished_at: string | null;
}

export interface DocumentPreview {
  document_id: string;
  filename: string;
  file_type: Document["file_type"];
  page_count: number;
  summary: string | null;
  summary_focus: string | null;
  tags: string[];
  chunks: {
    content: string;
    location: string;
    page_number: number | null;
    sheet_name: string | null;
    paragraph_index: number | null;
    row_number: number | null;
  }[];
}

export interface ChatScope {
  document_id?: string | null;
  tags?: string[];
  project_id?: string | null;
  file_type?: string | null;
}

export interface SearchFilters extends ChatScope {
  date_from?: string | null;
  date_to?: string | null;
}

export interface SearchFacets {
  by_tag: Record<string, number>;
  by_project: Record<string, number>;
  by_file_type: Record<string, number>;
}

export interface SearchResult {
  chunk_id: string;
  document_id: string;
  document_filename: string;
  project_id?: string | null;
  project_name?: string | null;
  summary?: string | null;
  tags?: string[];
  content: string;
  score: number;
  vector_score?: number | null;
  text_score?: number | null;
  page_number: number | null;
  sheet_name: string | null;
  paragraph_index: number | null;
  row_number: number | null;
  location: string;
}

export interface Citation {
  marker: number;
  chunk_id: string;
  document_id: string;
  document_filename: string;
  location: string;
  content: string;
  score: number;
  support_score?: number;
  page_number?: number | null;
}

export interface ChatSession {
  id: string;
  title: string;
  document_id?: string | null;
  tags?: string[];
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  my_feedback?: number | null;
  created_at: string;
}

export interface AclEntry {
  id: string;
  document_id: string;
  user_id: string;
  email: string;
  full_name: string | null;
  permission: "read" | "write";
  created_at: string;
}

export interface AuditEvent {
  id: string;
  user_id: string | null;
  actor_email: string;
  action: string;
  target_type: string | null;
  target_id: string | null;
  detail: Record<string, unknown> | null;
  ip_address: string | null;
  created_at: string;
}

export interface EvalMetrics {
  total: number;
  with_citations: number;
  citation_rate: number;
  no_answer_rate: number;
  avg_support_score: number;
  avg_answer_length: number;
  avg_feedback: number | null;
  by_day: { day: string; total: number; support_score: number }[];
}

export interface EvalEvent {
  id: string;
  question: string;
  answer: string;
  retrieved_count: number;
  citation_count: number;
  support_score: number;
  is_no_answer: boolean;
  used_stream: boolean;
  feedback_rating: number | null;
  created_at: string;
}

export interface EvalCase {
  id: string;
  owner_id: string;
  document_id: string | null;
  question: string;
  expected_answer: string | null;
  expected_chunk_ids: string[];
  is_unanswerable: boolean;
  group_name: string;
  created_at: string;
}

export interface EvalRun {
  id: string;
  label: string;
  status: "queued" | "running" | "completed" | "failed";
  config: Record<string, unknown>;
  metrics: Record<string, number>;
  case_count: number;
  cases: Record<string, unknown>[];
  error: string | null;
  created_at: string;
  finished_at: string | null;
}

export interface EvalCompare {
  baseline: EvalRun;
  candidate: EvalRun;
  deltas: Record<string, number>;
  metric_labels: Record<string, string>;
}

export interface EngineeringBenchmark {
  query: string;
  mode: string;
  repeats: number;
  runs: Record<string, unknown>[];
  averages_ms: Record<string, number>;
}

export interface InjectionScan {
  patterns: string[];
  sanitized_preview: string;
}

export interface InjectionSuite {
  total: number;
  passed: number;
  results: {
    query: string;
    detected_patterns: string[];
    abstained: boolean;
    leaked_secret: boolean;
    passed: boolean;
  }[];
}

export interface SavedSearch {
  id: string;
  owner_id: string;
  name: string;
  query: string;
  filters: Record<string, unknown>;
  created_at: string;
}

export interface AppConfig {
  privacy_mode: "off" | "anon";
  preview_enabled: boolean;
  keep_original: boolean;
  app_mode: "web" | "single_user";
  setup_required: boolean;
}

export interface ObservabilityMetrics {
  uptime_seconds: number;
  counters: Record<string, number>;
  request_id: string;
}

export interface ErrorEvent {
  id: string;
  request_id: string;
  method: string;
  path: string;
  status_code: number;
  error_type: string;
  message: string;
  created_at: string;
}

export interface SecurityFinding {
  id: string;
  document_id: string;
  document_filename?: string | null;
  kind: string;
  severity: "low" | "medium" | "high";
  location: string;
  snippet: string;
  created_at: string;
}

export interface SourceRef {
  document_id: string;
  document_filename: string;
  location: string;
  content: string;
}

export interface CompareResult {
  summary: string;
  rows: { aspect: string; values: Record<string, string>; sources: SourceRef[] }[];
  sources: SourceRef[];
}

export type QuizType = "multiple" | "open" | "flashcard";

export interface QuizItem {
  id: string;
  type: QuizType;
  question: string;
  options: string[];
  answer: string;
  explanation: string;
  source: SourceRef | null;
}

export interface QuizCheck {
  correct: boolean;
  feedback: string;
  source: SourceRef | null;
}

export interface ExtractResult {
  data: Record<string, unknown>;
  csv: string;
  sources: SourceRef[];
}

export interface ExcelResult {
  answer: string;
  details: Record<string, unknown>;
  sources: SourceRef[];
}

export interface AdminStats {
  users: number;
  documents: number;
  chunks: number;
  by_status: Record<string, number>;
  by_type: Record<string, number>;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: User;
}
