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
  } | null;
  indexed_at: string;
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
  symbols: Record<string, unknown> | null;
}

export interface ApiErrorShape {
  error?: {
    code?: string;
    message?: string;
    details?: unknown;
  };
  detail?: string;
}
