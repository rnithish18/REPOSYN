import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { GitPullRequest, RefreshCw, Sparkles } from "lucide-react";
import { FindingCard } from "../components/FindingCard";
import {
  extractApiError,
  fetchJobFindings,
  fetchRepositories,
  fetchRepositoryJobs,
  reviewPullRequest,
  runJobCodeReview,
  updateFindingStatus,
} from "../services/api";
import { useAuthStore } from "../store/authStore";
import type { PullRequestReviewResponse } from "../types/api";

export const ReviewPage: React.FC = () => {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { selectedRepoId, setSelectedRepoId, activeJobId, setActiveJobId } = useAuthStore();
  const [categoryFilter, setCategoryFilter] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [prUrl, setPrUrl] = useState("");
  const [prResult, setPrResult] = useState<PullRequestReviewResponse | null>(null);
  const [prError, setPrError] = useState<string | null>(null);

  const reposQuery = useQuery({ queryKey: ["repositories"], queryFn: fetchRepositories });
  const repos = reposQuery.data?.items ?? [];

  useEffect(() => {
    if (!selectedRepoId && repos.length > 0) setSelectedRepoId(repos[0].id);
  }, [repos, selectedRepoId, setSelectedRepoId]);

  const activeRepo = repos.find((r) => r.id === selectedRepoId) ?? repos[0] ?? null;

  const jobsQuery = useQuery({
    queryKey: ["repo-jobs", activeRepo?.id],
    queryFn: () => fetchRepositoryJobs(activeRepo!.id),
    enabled: Boolean(activeRepo?.id),
  });
  const jobs = jobsQuery.data?.items ?? [];

  useEffect(() => {
    if (jobs.length > 0 && (!activeJobId || !jobs.some((j) => j.id === activeJobId))) {
      setActiveJobId(jobs[0].id);
    }
  }, [jobs, activeJobId, setActiveJobId]);

  const reviewQuery = useQuery({
    queryKey: ["review-findings", activeJobId],
    queryFn: () =>
      fetchJobFindings(activeJobId!, {
        type: "code_review",
        limit: 100,
      }),
    enabled: Boolean(activeJobId),
  });

  const refreshReviewMutation = useMutation({
    mutationFn: () => runJobCodeReview(activeJobId!),
    onSuccess: () => {
      setErrorMsg(null);
      queryClient.invalidateQueries({ queryKey: ["review-findings", activeJobId] });
    },
    onError: (err) => setErrorMsg(extractApiError(err)),
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      updateFindingStatus(id, status),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["review-findings", activeJobId] }),
  });

  const prMutation = useMutation({
    mutationFn: (url: string) => reviewPullRequest(url),
    onMutate: () => setPrError(null),
    onSuccess: (res) => setPrResult(res),
    onError: (err) => setPrError(extractApiError(err)),
  });

  const items = (reviewQuery.data?.items ?? []).filter(
    (f) => !categoryFilter || f.category === categoryFilter
  );

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Sparkles size={20} className="text-[#ff7a18]" />
          <div>
            <h1 className="font-display text-xl font-bold text-white">Code Review</h1>
            <p className="text-xs text-[#aab2b9]">
              Maintainability, duplication, complexity, naming, and documentation suggestions separated from bugs.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={activeRepo?.id ?? ""}
            onChange={(e) => setSelectedRepoId(e.target.value)}
            className="px-3 py-2 rounded-lg bg-[#090b0d] border border-[#222933] text-xs text-white"
          >
            {repos.map((r) => (
              <option key={r.id} value={r.id}>
                {r.owner}/{r.name}
              </option>
            ))}
          </select>

          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="px-3 py-2 rounded-lg bg-[#090b0d] border border-[#222933] text-xs text-white"
          >
            <option value="">All categories</option>
            <option value="complexity">Complexity</option>
            <option value="duplication">Duplication</option>
            <option value="documentation">Documentation</option>
            <option value="maintainability">Maintainability</option>
            <option value="lint_style">Lint & Readability</option>
          </select>

          <button
            type="button"
            disabled={!activeJobId || refreshReviewMutation.isPending}
            onClick={() => refreshReviewMutation.mutate()}
            className="px-3.5 py-2 rounded-lg bg-[#141a21] border border-[#222933] hover:border-[#ff7a18]/60 text-xs font-medium text-white inline-flex items-center gap-1.5"
          >
            <RefreshCw size={13} className={refreshReviewMutation.isPending ? "animate-spin" : ""} />
            <span>Run / Refresh Review</span>
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="p-3 rounded-lg bg-[#ff7a18]/10 border border-[#ff7a18]/40 text-xs text-[#ffb380]">
          {errorMsg}
        </div>
      )}

      {/* Read-only Pull Request Review */}
      <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <GitPullRequest size={18} className="text-[#c7ff35]" />
            <div>
              <h2 className="font-display text-base font-semibold text-white">
                Pull Request Review (Read-Only)
              </h2>
              <p className="text-xs text-[#aab2b9]">
                Fetches only changed files and diff hunks from a GitHub PR URL and runs agents without commenting or writing to GitHub.
              </p>
            </div>
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (prUrl.trim()) prMutation.mutate(prUrl.trim());
          }}
          className="flex flex-wrap items-center gap-2.5"
        >
          <input
            type="url"
            value={prUrl}
            onChange={(e) => setPrUrl(e.target.value)}
            placeholder="https://github.com/owner/repo/pull/123"
            className="flex-1 min-w-[260px] px-3.5 py-2 rounded-lg bg-[#090b0d] border border-[#222933] text-xs text-white placeholder-[#6f7883]"
          />
          <button
            type="submit"
            disabled={!prUrl.trim() || prMutation.isPending}
            className="px-4 py-2 rounded-lg bg-[#ff7a18] hover:bg-[#ff8c38] disabled:opacity-50 text-[#090b0d] text-xs font-semibold inline-flex items-center gap-1.5"
          >
            <GitPullRequest size={14} />
            <span>{prMutation.isPending ? "Analyzing PR Diff..." : "Review PR Changes"}</span>
          </button>
        </form>

        {prError && (
          <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-red-400">
            {prError}
          </div>
        )}

        {prResult && (
          <div className="space-y-4 pt-2 border-t border-[#1b222c]">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div>
                <span className="font-semibold text-white">
                  #{prResult.pr_number}: {prResult.title}
                </span>
                <span className="ml-2 font-mono-code text-[#6f7883]">
                  {prResult.base_ref} ← {prResult.head_ref} ({prResult.state})
                </span>
              </div>
              <span className="font-mono-code text-[#c7ff35]">
                {prResult.changed_files.length} changed file(s) · {prResult.findings.length} finding(s)
              </span>
            </div>

            {prResult.review_summary && (
              <div className="p-3.5 rounded-lg bg-[#090b0d] border border-[#222933] space-y-2 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-white">PR Review Summary</span>
                  <span className="px-2 py-0.5 rounded bg-[#141a21] border border-[#ff7a18]/50 font-mono-code text-[11px] uppercase text-[#ff7a18]">
                    Risk: {prResult.review_summary.risk_level}
                  </span>
                </div>
                <p className="text-[#aab2b9]">{prResult.review_summary.overview}</p>
                <div className="flex flex-wrap gap-3 font-mono-code text-[11px] text-[#c7ff35]">
                  <span>+{prResult.review_summary.additions_total} / -{prResult.review_summary.deletions_total} lines</span>
                  <span>{prResult.review_summary.in_diff_hunk_count} in diff hunk</span>
                </div>
              </div>
            )}

            {prResult.findings.length === 0 ? (
              <p className="text-xs text-[#aab2b9]">
                No findings reported inside the changed diff hunks of this PR.
              </p>
            ) : (
              <div className="divide-y divide-[#222933] rounded-lg border border-[#222933] bg-[#090b0d]">
                {prResult.findings.map((f, idx) => (
                  <div key={`${f.file_path}-${f.line_start}-${idx}`} className="p-3.5 space-y-1.5 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="px-2 py-0.5 rounded bg-[#141a21] border border-[#222933] font-mono-code text-[11px] uppercase text-[#ff7a18]">
                          {f.severity}
                        </span>
                        <span className="font-semibold text-white">{f.title}</span>
                        {f.in_diff_hunk && (
                          <span className="px-1.5 py-0.5 rounded bg-[#c7ff35]/10 border border-[#c7ff35]/40 text-[#c7ff35] font-mono-code text-[10px]">
                            in diff hunk
                          </span>
                        )}
                      </div>
                      <span className="font-mono-code text-[#aab2b9]">
                        {f.file_path}:{f.line_start ?? "?"}
                      </span>
                    </div>
                    <p className="text-[#aab2b9]">{f.description}</p>
                    {f.recommendation && (
                      <p className="text-[11px] text-[#c7ff35]">Fix: {f.recommendation}</p>
                    )}
                  </div>
                ))}
              </div>
            )}

            {(prResult.existing_findings ?? []).length > 0 && (
              <details className="rounded-lg border border-[#222933] bg-[#090b0d] p-3 text-xs">
                <summary className="cursor-pointer font-mono-code text-[#aab2b9] hover:text-white">
                  Existing issues (not from this PR) ({(prResult.existing_findings ?? []).length})
                </summary>
                <div className="mt-3 divide-y divide-[#1b222c]">
                  {(prResult.existing_findings ?? []).map((f, idx) => (
                    <div key={`existing-${f.file_path}-${f.line_start}-${idx}`} className="py-2.5 space-y-1">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-[#aab2b9]">{f.title}</span>
                        <span className="font-mono-code text-[#6f7883]">
                          {f.file_path}:{f.line_start ?? "?"} · {f.severity}
                        </span>
                      </div>
                      <p className="text-[11px] text-[#6f7883]">{f.description}</p>
                    </div>
                  ))}
                </div>
              </details>
            )}
          </div>
        )}
      </div>

      {!activeJobId ? (
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-8 text-center text-sm text-[#aab2b9]">
          Run an analysis job first to inspect Code Review recommendations.
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-8 text-center text-sm text-[#aab2b9]">
          No maintainability recommendations matched the selected category.
        </div>
      ) : (
        <div className="space-y-4">
          {items.map((finding) => (
            <FindingCard
              key={finding.id}
              finding={finding}
              onStatusChange={(id, status) => statusMutation.mutate({ id, status })}
              onOpenExplorer={(repoId) => {
                setSelectedRepoId(repoId);
                navigate("/explorer");
              }}
            />
          ))}
        </div>
      )}
    </div>
  );
};
