import React, { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Bot,
  Bug,
  CheckCircle2,
  Clock,
  FlaskConical,
  Network,
  Play,
  ShieldCheck,
  Sparkles,
  Square,
  XCircle,
} from "lucide-react";
import {
  cancelAnalysisJob,
  extractApiError,
  fetchAnalysisJob,
  fetchRepositories,
  fetchRepositoryJobs,
  startRepositoryAnalysis,
} from "../services/api";
import { useAuthStore } from "../store/authStore";
import type { AgentRun } from "../types/api";

const AGENT_META: Record<
  string,
  { label: string; purpose: string; icon: React.ComponentType<{ size?: number; className?: string }> }
> = {
  repository_intelligence: {
    label: "Repository Intelligence",
    purpose: "Architecture summary, entry points, modules, and dependency mapping.",
    icon: Network,
  },
  bug_hunter: {
    label: "Bug Hunter",
    purpose: "Logical errors, boundary checks, None/null handling, and exception paths.",
    icon: Bug,
  },
  security_guardian: {
    label: "Security Guardian",
    purpose: "Hardcoded secret redaction, Bandit/Semgrep alerts, and unsafe execution paths.",
    icon: ShieldCheck,
  },
  test_architect: {
    label: "Test Architect",
    purpose: "Syntax-validated pytest and Vitest unit tests with edge cases.",
    icon: FlaskConical,
  },
  code_review: {
    label: "Code Review",
    purpose: "Complexity, duplication, readability, naming, and maintainability suggestions.",
    icon: Sparkles,
  },
};

function agentStatusStyle(status: string): string {
  switch (status) {
    case "completed":
      return "bg-[#c7ff35]/15 border-[#c7ff35]/40 text-[#c7ff35]";
    case "running":
    case "queued":
      return "bg-[#ff7a18]/15 border-[#ff7a18]/40 text-[#ff7a18]";
    case "completed_with_warnings":
      return "bg-amber-500/15 border-amber-500/40 text-amber-300";
    case "failed":
      return "bg-red-500/15 border-red-500/40 text-red-400";
    default:
      return "bg-[#151b22] border-[#323c4a] text-[#aab2b9]";
  }
}

function AgentStatusIcon({ status }: { status: string }) {
  if (status === "completed") return <CheckCircle2 size={15} className="text-[#c7ff35]" />;
  if (status === "failed") return <XCircle size={15} className="text-red-400" />;
  if (status === "completed_with_warnings")
    return <AlertTriangle size={15} className="text-amber-300" />;
  return <Clock size={15} className="text-[#ff7a18]" />;
}

export const AgentsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { selectedRepoId, setSelectedRepoId, activeJobId, setActiveJobId } = useAuthStore();
  const [selectedAgent, setSelectedAgent] = useState<AgentRun | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const reposQuery = useQuery({
    queryKey: ["repositories"],
    queryFn: fetchRepositories,
  });

  const repos = useMemo(() => reposQuery.data?.items ?? [], [reposQuery.data?.items]);

  useEffect(() => {
    if (!selectedRepoId && repos.length > 0) {
      setSelectedRepoId(repos[0].id);
    }
  }, [repos, selectedRepoId, setSelectedRepoId]);

  const activeRepo = repos.find((r) => r.id === selectedRepoId) ?? repos[0] ?? null;

  const jobsQuery = useQuery({
    queryKey: ["repo-jobs", activeRepo?.id],
    queryFn: () => fetchRepositoryJobs(activeRepo!.id),
    enabled: Boolean(activeRepo?.id),
  });

  const jobs = useMemo(() => jobsQuery.data?.items ?? [], [jobsQuery.data?.items]);

  useEffect(() => {
    if (!jobsQuery.isSuccess) return;
    if (jobs.length > 0 && (!activeJobId || !jobs.some((j) => j.id === activeJobId))) {
      setActiveJobId(jobs[0].id);
    } else if (jobs.length === 0 && activeJobId !== null) {
      setActiveJobId(null);
    }
  }, [jobsQuery.isSuccess, jobs, activeJobId, setActiveJobId]);

  const jobDetailQuery = useQuery({
    queryKey: ["analysis-job", activeJobId],
    queryFn: () => fetchAnalysisJob(activeJobId!),
    enabled: Boolean(activeJobId),
    refetchInterval: (query) => {
      const st = query.state.data?.status;
      return st === "queued" || st === "running" ? 1500 : false;
    },
  });

  const startMutation = useMutation({
    mutationFn: (repoId: string) => startRepositoryAnalysis(repoId),
    onSuccess: (res) => {
      setErrorMsg(null);
      setActiveJobId(res.job_id);
      queryClient.invalidateQueries({ queryKey: ["repo-jobs", activeRepo?.id] });
    },
    onError: (err) => setErrorMsg(extractApiError(err)),
  });

  const cancelMutation = useMutation({
    mutationFn: cancelAnalysisJob,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["analysis-job", activeJobId] });
      queryClient.invalidateQueries({ queryKey: ["repo-jobs", activeRepo?.id] });
    },
  });

  if (repos.length === 0) {
    return (
      <div className="max-w-3xl mx-auto rounded-xl bg-[#0f1318] border border-[#222933] p-8 text-center">
        <Bot size={28} className="mx-auto text-[#ff7a18] mb-3" />
        <h1 className="font-display text-lg font-bold text-white">No Repository Connected</h1>
        <p className="mt-2 text-sm text-[#aab2b9]">
          Connect and index a GitHub repository on the Dashboard to orchestrate the five AI agents.
        </p>
      </div>
    );
  }

  const job = jobDetailQuery.data;
  const agentRuns: AgentRun[] = job?.agent_runs ?? [];

  return (
    <div className="max-w-7xl mx-auto space-y-5">
      <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-xl font-bold text-white">
            Five-Agent LangGraph Workspace
          </h1>
          <p className="mt-1 text-xs text-[#aab2b9]">
            Live execution status, provider mode, duration, and structured agent outputs.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <select
            value={activeRepo?.id ?? ""}
            onChange={(e) => {
              setSelectedRepoId(e.target.value);
              setSelectedAgent(null);
            }}
            className="px-3 py-2 rounded-lg bg-[#090b0d] border border-[#222933] text-sm text-white focus:outline-none focus:border-[#ff7a18]"
          >
            {repos.map((r) => (
              <option key={r.id} value={r.id}>
                {r.owner}/{r.name} ({r.branch})
              </option>
            ))}
          </select>

          {activeRepo && (
            <button
              type="button"
              disabled={
                activeRepo.indexing_status !== "indexed" ||
                startMutation.isPending ||
                job?.status === "running"
              }
              onClick={() => startMutation.mutate(activeRepo.id)}
              className="px-4 py-2 rounded-lg bg-[#ff7a18] hover:bg-[#ff8c38] disabled:opacity-50 text-[#090b0d] text-xs font-semibold inline-flex items-center gap-2 transition-colors"
            >
              <Play size={14} />
              <span>{startMutation.isPending ? "Starting..." : "Run 5-Agent Analysis"}</span>
            </button>
          )}

          {job && (job.status === "queued" || job.status === "running") && (
            <button
              type="button"
              onClick={() => cancelMutation.mutate(job.id)}
              className="px-3.5 py-2 rounded-lg border border-red-500/40 text-red-400 text-xs font-medium inline-flex items-center gap-1.5"
            >
              <Square size={13} />
              <span>Cancel</span>
            </button>
          )}
        </div>
      </div>

      {errorMsg && (
        <div className="p-3.5 rounded-lg bg-[#ff7a18]/10 border border-[#ff7a18]/40 text-xs text-[#ffb380]">
          {errorMsg}
        </div>
      )}

      {job ? (
        <>
          <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-4 flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2.5 text-xs">
                <span className="font-mono-code text-[#6f7883]">JOB {job.id.slice(0, 8)}</span>
                <span
                  className={`px-2 py-0.5 rounded border font-mono-code uppercase ${agentStatusStyle(
                    job.status
                  )}`}
                >
                  {job.status}
                </span>
                <span className="text-[#aab2b9]">stage: {job.current_stage}</span>
              </div>
              <p className="text-xs text-[#6f7883]">
                Provider: <strong className="text-white">{job.provider_used}</strong>
                {job.model_used ? ` (${job.model_used})` : ""} • Findings:{" "}
                <strong className="text-[#c7ff35]">
                  {job.summary?.total_findings ?? 0}
                </strong>{" "}
                • Test Suggestions:{" "}
                <strong className="text-white">
                  {job.summary?.test_suggestions_count ?? 0}
                </strong>
              </p>
            </div>
            <div className="w-48">
              <div className="flex justify-between text-[11px] font-mono-code text-[#aab2b9] mb-1">
                <span>Progress</span>
                <span>{job.progress_pct}%</span>
              </div>
              <div className="h-2 rounded-full bg-[#161c24] overflow-hidden">
                <div
                  className="h-full bg-[#ff7a18] transition-all duration-300"
                  style={{ width: `${job.progress_pct}%` }}
                />
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {agentRuns.map((run) => {
              const meta = AGENT_META[run.agent_name] ?? {
                label: run.agent_name,
                purpose: "Specialized REPOSYN agent",
                icon: Bot,
              };
              const Icon = meta.icon;
              const isSelected = selectedAgent?.id === run.id;
              return (
                <button
                  key={run.id}
                  type="button"
                  onClick={() => setSelectedAgent(run)}
                  className={`text-left p-5 rounded-xl bg-[#0f1318] border transition-colors ${
                    isSelected
                      ? "border-[#c7ff35]"
                      : "border-[#222933] hover:border-[#323c4a]"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <div className="p-2 rounded-lg bg-[#151b22] border border-[#222933] text-[#ff7a18]">
                        <Icon size={17} />
                      </div>
                      <div>
                        <h2 className="text-sm font-semibold text-white">{meta.label}</h2>
                        <span className="text-[11px] font-mono-code text-[#6f7883]">
                          {run.provider_mode}
                        </span>
                      </div>
                    </div>
                    <span
                      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded border text-[10px] font-mono-code uppercase ${agentStatusStyle(
                        run.status
                      )}`}
                    >
                      <AgentStatusIcon status={run.status} />
                      <span>{run.status}</span>
                    </span>
                  </div>

                  <p className="mt-3 text-xs text-[#aab2b9] leading-relaxed">{meta.purpose}</p>

                  <div className="mt-4 pt-3 border-t border-[#1c232d] flex items-center justify-between text-[11px] font-mono-code text-[#6f7883]">
                    <span className="truncate">{run.current_activity}</span>
                    {run.duration_ms !== null && (
                      <span className="shrink-0 text-[#c7ff35]">{run.duration_ms} ms</span>
                    )}
                  </div>
                </button>
              );
            })}
          </div>

          {selectedAgent && (
            <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="font-display text-base font-semibold text-white">
                  {AGENT_META[selectedAgent.agent_name]?.label ?? selectedAgent.agent_name} — Detailed Output
                </h3>
                <span className="text-xs font-mono-code text-[#6f7883]">
                  status: {selectedAgent.status}
                </span>
              </div>
              {selectedAgent.error_message && (
                <p className="text-xs text-red-400">{selectedAgent.error_message}</p>
              )}
              <pre className="p-4 rounded-lg bg-[#090b0d] border border-[#222933] text-xs font-mono-code text-[#aab2b9] overflow-x-auto">
                {JSON.stringify(selectedAgent.result_json ?? {}, null, 2)}
              </pre>
            </div>
          )}
        </>
      ) : (
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-8 text-center">
          <Bot size={26} className="mx-auto text-[#ff7a18] mb-3" />
          <p className="text-sm font-medium text-white">No analysis runs yet for this repository</p>
          <p className="mt-1 text-xs text-[#aab2b9]">
            {activeRepo?.indexing_status === "indexed"
              ? "Click Run 5-Agent Analysis above to launch the LangGraph pipeline."
              : "Index this repository on the Dashboard first, then launch analysis."}
          </p>
        </div>
      )}
    </div>
  );
};
