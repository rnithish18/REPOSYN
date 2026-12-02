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

export interface ApiErrorShape {
  error?: {
    code?: string;
    message?: string;
    details?: unknown;
  };
  detail?: string;
}
