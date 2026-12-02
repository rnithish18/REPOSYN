import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import {
  Activity,
  AlertCircle,
  Bot,
  Bug,
  CheckCircle2,
  Cpu,
  Database,
  FileCode2,
  FlaskConical,
  FolderGit2,
  GitBranch,
  HardDrive,
  Plus,
  RefreshCw,
  ShieldAlert,
  Trash2,
} from "lucide-react";
import {
  checkBackend,
  connectRepository,
  deleteRepository,
  extractApiError,
  fetchRepositories,
  indexRepository,
} from "../services/api";
import { useAuthStore } from "../store/authStore";
import type { Repository } from "../types/api";

function statusBadgeClass(status: string): string {
  switch (status) {
    case "indexed":
      return "bg-[#c7ff35]/15 border-[#c7ff35]/40 text-[#c7ff35]";
    case "indexing":
      return "bg-[#ff7a18]/15 border-[#ff7a18]/40 text-[#ff7a18]";
    case "failed":
      return "bg-red-500/15 border-red-500/40 text-red-400";
    default:
      return "bg-[#151b22] border-[#323c4a] text-[#aab2b9]";
  }
}

export const DashboardPage: React.FC = () => {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { setSelectedRepoId } = useAuthStore();

  const [repoUrl, setRepoUrl] = useState("");
  const [branch, setBranch] = useState("");
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: checkBackend,
    retry: 1,
  });

  const reposQuery = useQuery({
    queryKey: ["repositories"],
    queryFn: fetchRepositories,
    refetchInterval: (query) => {
      const items = query.state.data?.items ?? [];
      return items.some((r) => r.indexing_status === "indexing") ? 2000 : false;
    },
  });

  const connectMutation = useMutation({
    mutationFn: connectRepository,
    onSuccess: (repo) => {
      setRepoUrl("");
      setBranch("");
      setSelectedRepoId(repo.id);
      setFeedback({
        type: "ok",
        text: `Connected ${repo.owner}/${repo.name} (${repo.branch}). Click Index to retrieve and analyze files.`,
      });
      queryClient.invalidateQueries({ queryKey: ["repositories"] });
    },
    onError: (err) => {
      setFeedback({ type: "err", text: extractApiError(err) });
    },
  });

  const indexMutation = useMutation({
    mutationFn: indexRepository,
    onSuccess: (res) => {
      setFeedback({ type: "ok", text: res.message });
      queryClient.invalidateQueries({ queryKey: ["repositories"] });
    },
    onError: (err) => {
      setFeedback({ type: "err", text: extractApiError(err) });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: deleteRepository,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["repositories"] });
    },
    onError: (err) => {
      setFeedback({ type: "err", text: extractApiError(err) });
    },
  });

  const handleConnect = (e: React.FormEvent) => {
    e.preventDefault();
    setFeedback(null);
    connectMutation.mutate({
      repository_url: repoUrl.trim(),
      branch: branch.trim() || undefined,
    });
  };

  const repos: Repository[] = reposQuery.data?.items ?? [];
  const totalFiles = repos.reduce((sum, r) => sum + (r.file_count || 0), 0);
  const indexedCount = repos.filter((r) => r.indexing_status === "indexed").length;
  const health = healthQuery.data;

  const statCards = [
    { label: "Connected Repositories", value: String(repos.length), icon: GitBranch, note: `${indexedCount} indexed` },
    { label: "Indexed Files", value: String(totalFiles), icon: FileCode2, note: "Python, JS, TS & configs" },
    { label: "Completed Jobs", value: "0", icon: Bot, note: "Analysis pipeline arrives in Phase 5–6" },
    { label: "Open Bug Findings", value: "0", icon: Bug, note: "Run analysis after indexing" },
    { label: "Security Findings", value: "0", icon: ShieldAlert, note: "Run analysis after indexing" },
    { label: "Test Suggestions", value: "0", icon: FlaskConical, note: "Run analysis after indexing" },
  ];

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-white">Workspace Overview</h1>
          <p className="mt-1 text-sm text-[#aab2b9]">
            Connect GitHub repositories, inspect filtered file trees, and monitor backend health.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            healthQuery.refetch();
            reposQuery.refetch();
          }}
          className="px-3.5 py-2 rounded-lg bg-[#11161c] border border-[#222933] hover:border-[#323c4a] text-xs font-medium text-[#aab2b9] hover:text-white inline-flex items-center gap-2 transition-colors self-start"
        >
          <RefreshCw size={14} className={healthQuery.isFetching || reposQuery.isFetching ? "animate-spin" : ""} />
          <span>Refresh</span>
        </button>
      </div>

      {/* Live Backend Connectivity Banner */}
      <section className="rounded-xl bg-[#0f1318] border border-[#222933] p-5">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="p-2.5 rounded-lg bg-[#151b22] border border-[#222933]">
              <Activity
                size={20}
                className={
                  healthQuery.isError
                    ? "text-[#ff7a18]"
                    : health?.status === "online"
                    ? "text-[#c7ff35]"
                    : "text-[#aab2b9]"
                }
              />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-white">
                Backend Connectivity:{" "}
                <span
                  className={
                    healthQuery.isError
                      ? "text-[#ff7a18]"
                      : health?.status === "online"
                      ? "text-[#c7ff35]"
                      : "text-[#aab2b9]"
                  }
                >
                  {healthQuery.isLoading
                    ? "Connecting..."
                    : healthQuery.isError
                    ? "Unavailable"
                    : `${health?.project ?? "REPOSYN"} (${health?.status ?? "unknown"})`}
                </span>
              </h2>
              <p className="mt-1 text-xs text-[#aab2b9]">
                {healthQuery.isError
                  ? extractApiError(healthQuery.error)
                  : health
                  ? `API v${health.version} • Environment: ${health.environment} • Inference mode: ${health.inference.mode}`
                  : "Checking FastAPI /api/v1/health endpoint..."}
              </p>
            </div>
          </div>

          {health && (
            <div className="flex flex-wrap gap-2 text-xs font-mono-code">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-[#141a21] border border-[#222933] text-[#aab2b9]">
                <Database size={13} className={health.database.connected ? "text-[#c7ff35]" : "text-[#ff7a18]"} />
                DB: {health.database.dialect}
              </span>
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-[#141a21] border border-[#222933] text-[#aab2b9]">
                <HardDrive size={13} className="text-[#c7ff35]" />
                Vector: {health.vector_store.provider}
              </span>
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-[#141a21] border border-[#222933] text-[#aab2b9]">
                <Cpu size={13} className={health.inference.groq_configured ? "text-[#c7ff35]" : "text-[#ff7a18]"} />
                LLM: {health.inference.groq_configured ? "Groq Ready" : "Fallback/Ollama"}
              </span>
            </div>
          )}
        </div>
      </section>

      {/* Connect GitHub Repository Form */}
      <section className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 space-y-4">
        <div className="flex items-center gap-2">
          <FolderGit2 size={18} className="text-[#ff7a18]" />
          <h2 className="font-display text-base font-semibold text-white">
            Connect a GitHub Repository
          </h2>
        </div>

        <form onSubmit={handleConnect} className="grid grid-cols-1 md:grid-cols-12 gap-3">
          <input
            type="url"
            required
            value={repoUrl}
            onChange={(e) => setRepoUrl(e.target.value)}
            placeholder="https://github.com/owner/repository"
            className="md:col-span-7 px-3.5 py-2.5 rounded-lg bg-[#090b0d] border border-[#222933] text-sm text-white placeholder-[#6f7883] focus:outline-none focus:border-[#ff7a18]"
          />
          <input
            type="text"
            value={branch}
            onChange={(e) => setBranch(e.target.value)}
            placeholder="Branch (optional, defaults to repo default)"
            className="md:col-span-3 px-3.5 py-2.5 rounded-lg bg-[#090b0d] border border-[#222933] text-sm text-white placeholder-[#6f7883] focus:outline-none focus:border-[#ff7a18]"
          />
          <button
            type="submit"
            disabled={connectMutation.isPending}
            className="md:col-span-2 px-4 py-2.5 rounded-lg bg-[#ff7a18] hover:bg-[#ff8c38] disabled:opacity-60 text-[#090b0d] text-sm font-semibold inline-flex items-center justify-center gap-2 transition-colors"
          >
            <Plus size={16} />
            <span>{connectMutation.isPending ? "Connecting..." : "Connect"}</span>
          </button>
        </form>

        {feedback && (
          <div
            className={`p-3 rounded-lg border text-xs flex items-start gap-2 ${
              feedback.type === "ok"
                ? "bg-[#c7ff35]/10 border-[#c7ff35]/40 text-[#c7ff35]"
                : "bg-[#ff7a18]/10 border-[#ff7a18]/40 text-[#ffb380]"
            }`}
          >
            {feedback.type === "ok" ? (
              <CheckCircle2 size={15} className="shrink-0 mt-0.5" />
            ) : (
              <AlertCircle size={15} className="shrink-0 mt-0.5" />
            )}
            <span>{feedback.text}</span>
          </div>
        )}
      </section>

      {/* Real Database Counts */}
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {statCards.map((card) => {
          const Icon = card.icon;
          return (
            <div key={card.label} className="p-5 rounded-xl bg-[#0f1318] border border-[#222933]">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#aab2b9]">{card.label}</span>
                <Icon size={16} className="text-[#ff7a18]" />
              </div>
              <p className="mt-3 font-display text-3xl font-bold text-white">{card.value}</p>
              <p className="mt-1 text-xs text-[#6f7883]">{card.note}</p>
            </div>
          );
        })}
      </section>

      {/* Connected Repositories List */}
      <section className="rounded-xl bg-[#0f1318] border border-[#222933] overflow-hidden">
        <div className="px-5 py-4 border-b border-[#222933] flex items-center justify-between">
          <h2 className="font-display text-base font-semibold text-white">
            Connected Repositories
          </h2>
          <span className="text-xs font-mono-code text-[#6f7883]">{repos.length} total</span>
        </div>

        {repos.length === 0 ? (
          <div className="p-8 text-center">
            <GitBranch size={26} className="mx-auto text-[#ff7a18] mb-3" />
            <p className="text-sm font-medium text-white">No repositories connected yet</p>
            <p className="mt-1 text-xs text-[#aab2b9]">
              Enter any public GitHub repository URL above (or add a GitHub token in Settings for private repositories).
            </p>
          </div>
        ) : (
          <div className="divide-y divide-[#222933]">
            {repos.map((repo) => (
              <div
                key={repo.id}
                className="p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4 hover:bg-[#12171e] transition-colors"
              >
                <div className="space-y-1.5 min-w-0">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="font-semibold text-white text-sm">
                      {repo.owner}/{repo.name}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-[#151b22] border border-[#222933] text-[11px] font-mono-code text-[#aab2b9]">
                      {repo.branch}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded border text-[11px] font-mono-code uppercase ${statusBadgeClass(
                        repo.indexing_status
                      )}`}
                    >
                      {repo.indexing_status}
                    </span>
                  </div>
                  <p className="text-xs text-[#6f7883] truncate">
                    {repo.description || repo.repo_url}
                  </p>
                  <div className="flex flex-wrap gap-4 text-xs text-[#aab2b9] font-mono-code">
                    <span>{repo.file_count} files indexed</span>
                    <span>{repo.skipped_file_count} skipped</span>
                    <span>{(repo.total_bytes / 1024).toFixed(1)} KB</span>
                    {repo.commit_sha && <span>sha:{repo.commit_sha.slice(0, 7)}</span>}
                  </div>
                  {repo.index_error && (
                    <p className="text-xs text-[#ffb380] mt-1">{repo.index_error}</p>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2.5 shrink-0">
                  <button
                    type="button"
                    disabled={repo.indexing_status === "indexing" || indexMutation.isPending}
                    onClick={() => indexMutation.mutate(repo.id)}
                    className="px-3.5 py-2 rounded-lg bg-[#ff7a18] hover:bg-[#ff8c38] disabled:opacity-50 text-[#090b0d] text-xs font-semibold transition-colors"
                  >
                    {repo.indexing_status === "indexing" ? "Indexing..." : "Index Files"}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedRepoId(repo.id);
                      navigate("/explorer");
                    }}
                    className="px-3.5 py-2 rounded-lg bg-[#151b22] border border-[#222933] hover:border-[#c7ff35]/60 text-xs font-medium text-[#f4f6f7] hover:text-[#c7ff35] transition-colors"
                  >
                    Explore Code
                  </button>
                  <button
                    type="button"
                    onClick={() => deleteMutation.mutate(repo.id)}
                    aria-label={`Delete ${repo.owner}/${repo.name}`}
                    className="p-2 rounded-lg border border-[#222933] text-[#6f7883] hover:text-red-400 hover:border-red-500/40 transition-colors"
                  >
                    <Trash2 size={15} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
};
