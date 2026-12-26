export interface HealthResponse {
  status: "online" | "degraded" | string;
  project: string;
  version: string;
  environment: string;
  database: {
    connected: boolean;
    dialect: string;
  };
  vector_store: {
    provider: string;
    persist_dir_exists: boolean;
  };
  inference: {
    groq_configured: boolean;
    groq_model: string | null;
    ollama_base_url: string;
    ollama_model: string;
    mode: string;
  };
  scanners: {
    ruff: boolean;
    bandit: boolean;
    semgrep: boolean;
    detect_secrets: boolean;
  };
}

export interface User {
  id: string;
  name: string;
  email: string;
  preferred_provider: "auto" | "groq" | "ollama" | string;
  preferred_model: string | null;
  has_github_token: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface ProviderSettingsResponse {
  preferred_provider: "auto" | "groq" | "ollama" | string;
  preferred_model: string | null;
  has_github_token: boolean;
  server_groq_configured: boolean;
  default_groq_model: string;
  ollama_base_url: string;
  default_ollama_model: string;
}

export interface IngestionSummary {
  included_count: number;
  skipped_count: number;
  skipped_breakdown: Record<string, number>;
  language_breakdown: Record<string, number>;
  tree_truncated: boolean;
  total_bytes: number;
}

export interface CodeSummary {
  total_classes: number;
  total_functions: number;
  total_imports: number;
  entry_points: string[];
  parser_warnings: Array<{
    file_path: string;
    language: string;
    line: number;
    message: string;
  }>;
  complex_functions: Array<{
    file_path: string;
    symbol: string;
    complexity: number;
    line_start: number;
    line_end: number;
  }>;
}

export interface Repository {
  id: string;
  repo_url: string;
  name: string;
  owner: string;
  branch: string;
  default_branch: string;
  available_branches: string[];
  commit_sha: string | null;
  description: string | null;
  source_type: string;
  indexing_status: "pending" | "indexing" | "indexed" | "failed" | string;
  index_error: string | null;
  file_count: number;
  skipped_file_count: number;
  total_bytes: number;
  ingestion_summary: IngestionSummary | null;
  code_summary: CodeSummary | null;
  last_indexed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface RepositoryListResponse {
  total: number;
  skip: number;
  limit: number;
  items: Repository[];
}

export interface RepoFileSummary {
  id: string;
  file_path: string;
  language: string;
  size_bytes: number;
  line_count: number;
  content_hash: string;
  symbols_summary: {
    functions: number;
    classes: number;
    imports: number;
    warnings?: number;
  } | null;
  indexed_at: string;
}

export interface ParsedSymbolMethod {
  name: string;
  args: string[];
  is_async?: boolean;
  line_start: number;
  line_end: number;
  complexity?: number;
}

export interface ParsedSymbolClass {
  name: string;
  bases: string[];
  methods: ParsedSymbolMethod[];
  line_start: number;
  line_end: number;
}

export interface ParsedSymbolImport {
  module: string;
  names: string[];
  level: number;
  line: number;
}

export interface ParsedSymbols {
  language: string;
  file_path: string;
  classes: ParsedSymbolClass[];
  functions: ParsedSymbolMethod[];
  imports: ParsedSymbolImport[];
  warnings: Array<{ type: string; line: number; message: string }>;
}

export interface RepoFileContentResponse {
  id: string;
  repository_id: string;
  file_path: string;
  language: string;
  size_bytes: number;
  line_count: number;
  content_hash: string;
  content: string;
  symbols: ParsedSymbols | null;
}

export interface DependencyGraphResponse {
  repository_id: string;
  nodes: Array<{
    id: string;
    language: string;
    in_degree: number;
    out_degree: number;
  }>;
  edges: Array<{
    id: string;
    source_file: string;
    target_file: string;
    relation: string;
    symbol_imported: string | null;
    is_cycle: boolean;
  }>;
  cycles: string[][];
  external_packages: Array<{ name: string; import_count: number }>;
  metrics: {
    internal_file_count: number;
    internal_edge_count: number;
    external_package_count: number;
    cycle_count: number;
    top_hubs: Array<{ id: string; in_degree: number; out_degree: number }>;
  };
}

export interface ChatCitation {
  file_path: string;
  line_start: number;
  line_end: number;
  symbol: string;
  score: number;
  snippet: string;
}

export interface ChatAskResponse {
  repository_id: string;
  answer: string;
  citations: ChatCitation[];
  sufficient_evidence: boolean;
  provider_used: string;
  model_used: string | null;
  notice: string | null;
  message_id: string;
}

export interface ChatMessageItem {
  id: string;
  role: "user" | "assistant" | string;
  message: string;
  citations: ChatCitation[];
  provider_used: string;
  created_at: string;
}

export interface AgentRun {
  id: string;
  agent_name: string;
  status: "waiting" | "queued" | "running" | "completed" | "completed_with_warnings" | "failed" | "skipped" | "cancelled" | string;
  current_activity: string;
  progress_pct: number;
  provider_mode: string;
  model_used: string | null;
  result_json: Record<string, unknown> | null;
  error_message: string | null;
  duration_ms: number | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface AnalysisJob {
  id: string;
  repo_id: string;
  status: string;
  options: Record<string, boolean>;
  provider_used: string;
  model_used: string | null;
  progress_pct: number;
  current_stage: string;
  summary: {
    total_findings?: number;
    severity_counts?: Record<string, number>;
    type_counts?: Record<string, number>;
    test_suggestions_count?: number;
    failed_agents?: string[];
    warnings?: string[];
    scanner_metadata?: Record<string, unknown>;
  } | null;
  error_message: string | null;
  cancel_requested: boolean;
  agent_runs: AgentRun[];
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface FindingItem {
  id: string;
  job_id: string;
  repo_id: string;
  agent_name: string;
  type: "bug" | "security" | "code_review" | "parser_warning" | string;
  category: string;
  severity: "critical" | "high" | "medium" | "low" | "info" | string;
  title: string;
  description: string;
  file_path: string;
  line_start: number | null;
  line_end: number | null;
  evidence: string;
  reproduction_scenario: string | null;
  recommendation: string;
  scanner_source: string;
  rule_id: string | null;
  confidence: number;
  status: string;
  created_at: string;
}

export interface TestSuggestionItem {
  id: string;
  repo_id: string;
  job_id: string | null;
  finding_id: string | null;
  file_path: string;
  function_name: string;
  framework: string;
  language: string;
  test_code: string;
  test_plan: { summary?: string; mocks_needed?: string[] };
  edge_cases: string[];
  validation_status: string;
  validation_error: string | null;
  created_at: string;
}

export interface SymbolSearchEntry {
  file_path: string;
  language: string;
  kind: string;
  name: string;
  line_start: number;
  line_end: number;
  complexity: number | null;
  args: string[];
}

export interface CodeReviewResponse {
  job_id: string;
  summary: string;
  total_recommendations: number;
  recommendations: FindingItem[];
}

export interface AnalyticsSummary {
  total_repositories: number;
  indexed_repositories: number;
  total_indexed_files: number;
  total_jobs: number;
  completed_jobs: number;
  total_findings: number;
  open_bug_findings: number;
  security_findings: number;
  code_review_findings: number;
  test_suggestions_count: number;
  severity_breakdown: Record<string, number>;
  category_breakdown: Record<string, number>;
  recent_jobs: Array<{
    id: string;
    repo_id: string;
    repository: string;
    status: string;
    provider_used: string;
    total_findings: number;
    duration_seconds: number | null;
    created_at: string;
  }>;
}

export interface ApiErrorShape {
  error?: {
    code?: string;
    message?: string;
    details?: unknown;
  };
  detail?: string;
}

export interface EvidenceTrailItem {
  finding_id: string;
  file_path: string;
  commit_sha: string;
  commit_valid: boolean;
  file_exists: boolean;
  line_start: number | null;
  line_end: number | null;
  total_lines: number;
  line_valid: boolean;
  evidence_status: "verified" | "partial_line_mismatch" | "missing_file" | "no_line_info";
  source_excerpt: string;
  verification_notes: string;
}

export interface EvidenceTrailResponse {
  job_id: string;
  repository_id: string;
  commit_sha: string;
  total_checked: number;
  verified_count: number;
  mismatch_count: number;
  no_line_count: number;
  items: EvidenceTrailItem[];
}

export interface ProofModeResponse {
  finding_id: string;
  status: "reproduced" | "not_reproduced" | "sandbox_unavailable" | "execution_error";
  confirmed_bug: boolean;
  framework: string;
  test_code: string;
  syntax_status: string;
  syntax_error: string | null;
  container_isolated: boolean;
  container_constraints: string[];
  exit_code: number | null;
  output: string;
}

export interface FixPreviewResponse {
  finding_id: string;
  patched_file_path: string;
  patch_diff: string;
  before_code: string;
  after_code: string;
  verification_status: "Verified" | "Unverified";
  verification_label?: string;
  provider_used: string;
  model_used: string;
  container_isolated: boolean;
  test_output: string;
  error: string | null;
}

export interface BlastRadiusNode {
  id: string;
  label: string;
  file_path: string;
  symbol_name: string | null;
  language: string;
  hop: number;
  is_target: boolean;
  caller_count: number;
}

export interface BlastRadiusEdge {
  source: string;
  target: string;
  relation: string;
  hop: number;
}

export interface BlastRadiusResponse {
  repository_id: string;
  target_file: string;
  symbol_name: string | null;
  max_depth: number;
  nodes: BlastRadiusNode[];
  edges: BlastRadiusEdge[];
  impacted_files: Array<{
    file_path: string;
    hop: number;
    language: string;
    relation: string;
  }>;
  impacted_symbols: Array<{
    file_path: string;
    caller_symbol: string;
    line: number;
    relation: string;
  }>;
  metrics: {
    direct_dependents: number;
    transitive_dependents: number;
    caller_count: number;
    risk_level: "low" | "medium" | "high" | string;
  };
}

export interface ScanComparisonFinding {
  id: string;
  type: string;
  severity: string;
  title: string;
  file_path: string;
  line_start: number | null;
  scanner_source: string;
  rule_id: string | null;
  status: string;
}

export interface ScanComparisonResponse {
  repository_id: string;
  comparable: boolean;
  message: string | null;
  base_job_id: string | null;
  target_job_id: string | null;
  base_created_at: string | null;
  target_created_at: string | null;
  base_total: number | null;
  target_total: number | null;
  new_count: number | null;
  resolved_count: number | null;
  unchanged_count: number | null;
  new_findings: ScanComparisonFinding[];
  resolved_findings: ScanComparisonFinding[];
  unchanged_findings: ScanComparisonFinding[];
}

export interface HealthScoreBreakdown {
  severity_penalty: number;
  complexity_penalty: number;
  coverage_gap_penalty: number;
  open_findings: number;
  complex_functions: number;
  total_functions: number;
  test_suggestions: number;
}

export interface HealthTrendPoint {
  job_id: string;
  created_at: string;
  status: string;
  score: number;
  open_findings: number;
  severity_penalty: number;
  complexity_penalty: number;
  coverage_gap_penalty: number;
}

export interface RepositoryHealthResponse {
  repository_id: string;
  scan_count: number;
  current_score: number | null;
  formula: string;
  breakdown: HealthScoreBreakdown | null;
  trend: HealthTrendPoint[];
}

export interface DependencyVulnerabilityItem {
  package: string;
  version: string;
  advisory_id: string;
  fixed_version: string;
  severity: string;
  file_path: string;
  scanner_source: string;
}

export interface DependencyScanResponse {
  job_id: string;
  pip_audit_status: string;
  npm_audit_status: string;
  container_isolated: boolean;
  findings_added: number;
  notices: string[];
  vulnerabilities: DependencyVulnerabilityItem[];
}

export interface PullRequestChangedFile {
  file_path: string;
  status: string;
  additions: number;
  deletions: number;
  patch_preview: string;
}

export interface PullRequestFindingOut {
  agent: string;
  type: string;
  category: string;
  severity: string;
  title: string;
  description: string;
  file_path: string;
  line_start: number | null;
  line_end: number | null;
  in_diff_hunk: boolean;
  evidence: string;
  recommendation: string;
  scanner_source: string;
  rule_id: string | null;
}

export interface PullRequestReviewSummary {
  overview: string;
  risk_level: "low" | "medium" | "high" | "critical";
  changed_files_count: number;
  additions_total: number;
  deletions_total: number;
  in_diff_hunk_count: number;
  severity_counts: Record<string, number>;
  highlights: string[];
}

export interface PullRequestReviewResponse {
  owner: string;
  name: string;
  pr_number: number;
  title: string;
  html_url: string;
  state: string;
  base_ref: string;
  head_ref: string;
  head_sha: string;
  review_summary: PullRequestReviewSummary;
  changed_files: PullRequestChangedFile[];
  agent_summaries: Array<Record<string, unknown>>;
  findings: PullRequestFindingOut[];
  existing_findings?: PullRequestFindingOut[];
}

export interface CommitTimelineEntry {
  sha: string;
  message: string;
  author: string;
  committed_at: string;
  files_changed: number;
}

export interface MostChangedFileItem {
  file_path: string;
  commit_touches: number;
  total_changes: number;
}

export interface RecurringFindingFileItem {
  file_path: string;
  scan_occurrences: number;
  total_findings: number;
  top_category: string;
}

export interface EvolutionTimelineResponse {
  repository_id: string;
  branch: string;
  scan_count: number;
  commits: CommitTimelineEntry[];
  most_changed_files: MostChangedFileItem[];
  recurring_finding_files: RecurringFindingFileItem[];
  github_notice: string | null;
}

export interface ArchitectureDiagramNode {
  id: string;
  label: string;
  layer: "frontend" | "backend" | "database" | "services";
  file_count: number;
  sample_files: string[];
  x: number;
  y: number;
}

export interface ArchitectureDiagramEdge {
  id: string;
  source: string;
  target: string;
  relation: string;
  uncertain: boolean;
  evidence: string;
}

export interface ArchitectureDiagramResponse {
  repository_id: string;
  repository: string;
  total_files_scanned: number;
  nodes: ArchitectureDiagramNode[];
  edges: ArchitectureDiagramEdge[];
}

export interface RepoMindDocsResponse {
  repository_id: string;
  markdown: string;
  citations: Array<{
    file_path: string;
    line_start: number;
    line_end: number;
    language: string;
  }>;
  provider_used: string;
  model_used: string;
}

export interface ExplainFunctionResponse {
  found: boolean;
  file_path: string;
  function_name: string;
  line_start: number;
  line_end: number;
  explanation: string;
  provider_used: string;
  model_used: string;
}

export interface CoverageGapResponse {
  repository_id: string;
  total_functions: number;
  covered_functions: number;
  uncovered_count: number;
  gaps: Array<{
    file_path: string;
    function_name: string;
    language: string;
    line_start: number;
    complexity: number;
  }>;
}

export interface TestSandboxRunResponse {
  test_id: string;
  status: string;
  passed: boolean;
  container_isolated: boolean;
  exit_code: number | null;
  output: string;
}

export interface AttackSimulationItem {
  id: string;
  category: string;
  risk_level: string;
  title: string;
  reproduced: boolean;
  evidence: string;
  recommended_fix: string;
}

export interface AttackSimulationResponse {
  status: string;
  container_isolated: boolean;
  container_constraints: string[];
  scenarios: AttackSimulationItem[];
  error: string | null;
}

export type WorkspaceRole = "owner" | "maintainer" | "reviewer" | "viewer";
export type AssignmentStatus = "open" | "in_progress" | "resolved" | "wont_fix";

export interface WorkspaceOut {
  id: string;
  name: string;
  description: string;
  owner_id: string;
  repo_id: string | null;
  my_role: WorkspaceRole;
  member_count: number;
  created_at: string;
}

export interface WorkspaceMemberOut {
  id: string;
  user_id: string;
  name: string;
  email: string;
  role: WorkspaceRole;
  created_at: string;
}

export interface WorkspaceDetailResponse {
  workspace: WorkspaceOut;
  members: WorkspaceMemberOut[];
}

export interface FindingAssignmentOut {
  id: string;
  workspace_id: string;
  finding_id: string;
  finding_title: string;
  finding_severity: string;
  file_path: string;
  assignee_user_id: string;
  assignee_name: string;
  assigned_by_user_id: string;
  status: AssignmentStatus;
  created_at: string;
  updated_at: string;
}

export interface FindingCommentOut {
  id: string;
  workspace_id: string;
  finding_id: string;
  author_user_id: string;
  author_name: string;
  body: string;
  created_at: string;
}

export interface WorkspaceActivityOut {
  id: string;
  workspace_id: string;
  actor_user_id: string;
  actor_name: string;
  action: string;
  target_type: string;
  target_id: string;
  detail: string;
  created_at: string;
}
