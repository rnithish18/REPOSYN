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

  it("displays backend health and connected repositories on authenticated dashboard", async () => {
    useAuthStore.getState().setSession("fake-jwt", {
      id: "user-1",
      name: "Nithish",
      email: "nithish@example.com",
      preferred_provider: "auto",
      preferred_model: null,
      has_github_token: false,
      created_at: new Date().toISOString(),
    });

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

    renderAt("/dashboard");
    expect(await screen.findByText(/REPOSYN \(online\)/i)).toBeInTheDocument();
    expect(await screen.findByText("octocat/sample-app")).toBeInTheDocument();
    expect(screen.getByText(/12 files indexed/i)).toBeInTheDocument();
  });
});
