import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppRoutes } from "../App";
import { useAuthStore } from "../store/authStore";
import * as apiModule from "../services/api";

function renderAt(route: string) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[route]}>
        <AppRoutes />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

function setSignedInSession() {
  useAuthStore.getState().setSession("fake-jwt", {
    id: "user-1",
    name: "Nithish",
    email: "nithish@example.com",
    preferred_provider: "auto",
    preferred_model: null,
    has_github_token: false,
    created_at: new Date().toISOString(),
  });
  useAuthStore.getState().setSelectedRepoId("repo-1");
  useAuthStore.getState().setActiveJobId("job-1");
}

function mockBaseApis() {
  vi.spyOn(apiModule, "checkBackend").mockResolvedValue({
    status: "online",
    project: "REPOSYN",
    version: "1.0.0",
    environment: "development",
    database: { connected: true, dialect: "postgresql" },
    vector_store: { provider: "chromadb", persist_dir_exists: false },
    inference: {
      groq_configured: false,
      groq_model: null,
      ollama_base_url: "http://localhost:11434",
      ollama_model: "qwen2.5-coder:7b",
      mode: "deterministic_or_ollama",
    },
    scanners: { ruff: true, bandit: true, semgrep: false, detect_secrets: true },
  });

  vi.spyOn(apiModule, "fetchRepositories").mockResolvedValue({
    total: 1,
    skip: 0,
    limit: 50,
    items: [
      {
        id: "repo-1",
        repo_url: "https://github.com/octocat/sample-app",
        name: "sample-app",
        owner: "octocat",
        branch: "main",
        default_branch: "main",
        available_branches: ["main", "dev"],
        commit_sha: "abc1234",
        description: "Sample repo",
        source_type: "github",
        indexing_status: "indexed",
        index_error: null,
        file_count: 12,
        skipped_file_count: 2,
        total_bytes: 4096,
        ingestion_summary: null,
        code_summary: null,
        last_indexed_at: new Date().toISOString(),
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      },
    ],
  });

  vi.spyOn(apiModule, "fetchAnalyticsSummary").mockResolvedValue({
    total_repositories: 1,
    indexed_repositories: 1,
    total_indexed_files: 12,
    total_jobs: 1,
    completed_jobs: 1,
    total_findings: 2,
    open_bug_findings: 1,
    security_findings: 1,
    code_review_findings: 0,
    test_suggestions_count: 3,
    severity_breakdown: { critical: 0, high: 1, medium: 1, low: 0, info: 0 },
    category_breakdown: { command_injection: 1, mutable_default_argument: 1 },
    recent_jobs: [
      {
        id: "job-1",
        repo_id: "repo-1",
        repository: "octocat/sample-app",
        status: "completed",
        provider_used: "deterministic_only",
        total_findings: 2,
        duration_seconds: 1.4,
        created_at: new Date().toISOString(),
      },
    ],
  });
}

describe("REPOSYN Web Application", () => {
  beforeEach(() => {
    useAuthStore.getState().logout();
    vi.restoreAllMocks();
  });

  it("renders REPOSYN landing page with hero and five agents", () => {
    renderAt("/");
    expect(screen.getByText(/Your Repository\./i)).toBeInTheDocument();
    expect(screen.getByText(/Five Specialized LangGraph Agents/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Connect GitHub Repository/i })).toBeInTheDocument();
  });

  it("redirects unauthenticated dashboard access to login", () => {
    renderAt("/dashboard");
    expect(screen.getByText(/Sign in to REPOSYN/i)).toBeInTheDocument();
  });

  it("displays backend health, repositories, and analytics metrics on dashboard", async () => {
    setSignedInSession();
    mockBaseApis();

    renderAt("/dashboard");
    expect(await screen.findByText(/REPOSYN \(online\)/i)).toBeInTheDocument();
    expect((await screen.findAllByText("octocat/sample-app")).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("12 files")).toBeInTheDocument();
  });

  it("renders bug and security findings with severity badges and redacted evidence", async () => {
    setSignedInSession();
    mockBaseApis();

    vi.spyOn(apiModule, "fetchRepositoryJobs").mockResolvedValue({
      repository_id: "repo-1",
      total: 1,
      items: [
        {
          id: "job-1",
          repo_id: "repo-1",
          status: "completed",
          options: {},
          provider_used: "deterministic_only",
          model_used: null,
          progress_pct: 100,
          current_stage: "completed",
          summary: { total_findings: 2 },
          error_message: null,
          cancel_requested: false,
          agent_runs: [],
          started_at: new Date().toISOString(),
          completed_at: new Date().toISOString(),
          created_at: new Date().toISOString(),
        },
      ],
    });

    vi.spyOn(apiModule, "fetchJobFindings").mockResolvedValue({
      job_id: "job-1",
      total: 1,
      items: [
        {
          id: "f-1",
          job_id: "job-1",
          repo_id: "repo-1",
          agent_name: "security_guardian",
          type: "security",
          category: "hardcoded_secret",
          severity: "high",
          title: "Potential hardcoded secret",
          description: "Secret redacted",
          file_path: "app/auth.py",
          line_start: 5,
          line_end: 5,
          evidence: "[REDACTED:secret]",
          reproduction_scenario: null,
          recommendation: "Use environment variables.",
          scanner_source: "detect-secrets",
          rule_id: "Secret Keyword",
          confidence: 0.85,
          status: "needs_review",
          created_at: new Date().toISOString(),
        },
      ],
    });

    renderAt("/security");
    expect(await screen.findByText(/Potential hardcoded secret/i)).toBeInTheDocument();
    expect(screen.getByText("HIGH")).toBeInTheDocument();
    expect(screen.getByText(/\[REDACTED:secret\]/i)).toBeInTheDocument();
  });

  it("renders Test Generation page with syntax validation status", async () => {
    setSignedInSession();
    mockBaseApis();

    vi.spyOn(apiModule, "fetchRepositoryJobs").mockResolvedValue({
      repository_id: "repo-1",
      total: 1,
      items: [
        {
          id: "job-1",
          repo_id: "repo-1",
          status: "completed",
          options: {},
          provider_used: "deterministic_only",
          model_used: null,
          progress_pct: 100,
          current_stage: "completed",
          summary: {},
          error_message: null,
          cancel_requested: false,
          agent_runs: [],
          started_at: new Date().toISOString(),
          completed_at: new Date().toISOString(),
          created_at: new Date().toISOString(),
        },
      ],
    });

    vi.spyOn(apiModule, "fetchRepositorySymbols").mockResolvedValue({
      repository_id: "repo-1",
      total: 1,
      items: [
        {
          file_path: "app/calc.py",
          language: "python",
          kind: "function",
          name: "add",
          line_start: 1,
          line_end: 2,
          complexity: 1,
          args: ["a", "b"],
        },
      ],
    });

    vi.spyOn(apiModule, "fetchJobTests").mockResolvedValue({
      job_id: "job-1",
      total: 1,
      items: [
        {
          id: "t-1",
          repo_id: "repo-1",
          job_id: "job-1",
          finding_id: null,
          file_path: "app/calc.py",
          function_name: "add",
          framework: "pytest",
          language: "python",
          test_code: "def test_add():\n    assert True\n",
          test_plan: { summary: "Covers add" },
          edge_cases: ["Zero inputs"],
          validation_status: "syntax_valid",
          validation_error: null,
          created_at: new Date().toISOString(),
        },
      ],
    });

    renderAt("/tests");
    expect(await screen.findByText(/app\/calc\.py :: add/i)).toBeInTheDocument();
    expect(screen.getByText("syntax_valid")).toBeInTheDocument();
  });
});
