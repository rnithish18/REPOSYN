import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { RefreshCw, Sparkles } from "lucide-react";
import { FindingCard } from "../components/FindingCard";
import {
  extractApiError,
  fetchJobFindings,
  fetchRepositories,
  fetchRepositoryJobs,
  runJobCodeReview,
  updateFindingStatus,
} from "../services/api";
import { useAuthStore } from "../store/authStore";

export const ReviewPage: React.FC = () => {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { selectedRepoId, setSelectedRepoId, activeJobId, setActiveJobId } = useAuthStore();
  const [categoryFilter, setCategoryFilter] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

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
