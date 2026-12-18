import React, { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { Bug, CheckCircle2, Search } from "lucide-react";
import { FindingCard } from "../components/FindingCard";
import {
  extractApiError,
  fetchJobEvidenceTrail,
  fetchJobFindings,
  fetchRepositories,
  fetchRepositoryJobs,
  generateBugFixPreview,
  proveFindingInSandbox,
  updateFindingStatus,
} from "../services/api";
import { useAuthStore } from "../store/authStore";
import type { FixPreviewResponse, ProofModeResponse } from "../types/api";

export const BugsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { selectedRepoId, setSelectedRepoId, activeJobId, setActiveJobId } = useAuthStore();
  const [severityFilter, setSeverityFilter] = useState("");
  const [fileFilter, setFileFilter] = useState("");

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

  const findingsQuery = useQuery({
    queryKey: ["bug-findings", activeJobId, severityFilter, fileFilter],
    queryFn: () =>
      fetchJobFindings(activeJobId!, {
        severity: severityFilter || undefined,
        file_path: fileFilter.trim() || undefined,
        limit: 100,
      }),
    enabled: Boolean(activeJobId),
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      updateFindingStatus(id, status),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["bug-findings", activeJobId] });
      queryClient.invalidateQueries({ queryKey: ["analytics-summary"] });
    },
  });

  const [proofResults, setProofResults] = useState<Record<string, ProofModeResponse>>({});
  const [provingId, setProvingId] = useState<string | null>(null);
  const [fixPreviewResults, setFixPreviewResults] = useState<Record<string, FixPreviewResponse>>({});
  const [generatingFixId, setGeneratingFixId] = useState<string | null>(null);

  const evidenceQuery = useQuery({
    queryKey: ["evidence-trail", activeJobId],
    queryFn: () => fetchJobEvidenceTrail(activeJobId!),
    enabled: Boolean(activeJobId),
  });

  const evidenceByFindingId = useMemo(() => {
    const map = new Map<string, NonNullable<typeof evidenceQuery.data>["items"][number]>();
    for (const item of evidenceQuery.data?.items ?? []) {
      map.set(item.finding_id, item);
    }
    return map;
  }, [evidenceQuery.data]);

  const proveMutation = useMutation({
    mutationFn: (findingId: string) => proveFindingInSandbox(activeJobId!, findingId),
    onMutate: (findingId) => setProvingId(findingId),
    onSuccess: (res) => {
      setProofResults((prev) => ({ ...prev, [res.finding_id]: res }));
      queryClient.invalidateQueries({ queryKey: ["bug-findings", activeJobId] });
    },
    onSettled: () => setProvingId(null),
  });

  const fixPreviewMutation = useMutation({
    mutationFn: (findingId: string) => generateBugFixPreview(activeJobId!, findingId),
    onMutate: (findingId) => setGeneratingFixId(findingId),
    onSuccess: (res) => {
      setFixPreviewResults((prev) => ({ ...prev, [res.finding_id]: res }));
    },
    onSettled: () => setGeneratingFixId(null),
  });

  const bugFindings = (findingsQuery.data?.items ?? []).filter(
    (f) => f.type === "bug" || f.type === "parser_warning"
  );

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Bug size={20} className="text-[#ff7a18]" />
          <div>
            <h1 className="font-display text-xl font-bold text-white">Bug Analysis</h1>
            <p className="text-xs text-[#aab2b9]">
              Potential logic errors, boundary-condition risks, and syntax warnings backed by evidence.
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
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value)}
            className="px-3 py-2 rounded-lg bg-[#090b0d] border border-[#222933] text-xs text-white"
          >
            <option value="">All severities</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>

          <div className="relative">
            <Search size={13} className="absolute left-3 top-1/2 -translate-y-1/2 text-[#6f7883]" />
            <input
              type="text"
              value={fileFilter}
              onChange={(e) => setFileFilter(e.target.value)}
              placeholder="Filter by file..."
              className="pl-8 pr-3 py-2 rounded-lg bg-[#090b0d] border border-[#222933] text-xs text-white placeholder-[#6f7883]"
            />
          </div>
        </div>
      </div>

      {evidenceQuery.data && (
        <div className="p-3.5 rounded-xl bg-[#11161c] border border-[#222933] flex flex-wrap items-center justify-between gap-2 text-xs text-[#aab2b9]">
          <div className="flex items-center gap-2">
            <CheckCircle2 size={15} className="text-[#c7ff35]" />
            <span>
              Evidence Trail: <strong className="text-white">{evidenceQuery.data.verified_count}</strong> of{" "}
              <strong className="text-white">{evidenceQuery.data.total_checked}</strong> findings verified against commit{" "}
              <code className="text-[#c7ff35]">{evidenceQuery.data.commit_sha.slice(0, 12)}</code>
            </span>
          </div>
          {evidenceQuery.data.mismatch_count > 0 && (
            <span className="text-amber-300 font-mono-code">
              {evidenceQuery.data.mismatch_count} mismatch(es)
            </span>
          )}
        </div>
      )}

      {!activeJobId ? (
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-8 text-center text-sm text-[#aab2b9]">
          Run an analysis job from the Dashboard or AI Agents page to inspect bug findings.
        </div>
      ) : findingsQuery.isLoading ? (
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-8 text-center text-sm text-[#aab2b9]">
          Loading bug findings...
        </div>
      ) : findingsQuery.isError ? (
        <div className="rounded-xl bg-[#0f1318] border border-red-500/30 p-8 text-center text-sm text-red-400">
          {extractApiError(findingsQuery.error)}
        </div>
      ) : bugFindings.length === 0 ? (
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-8 text-center text-sm text-[#aab2b9]">
          No bug findings match the current filter criteria.
        </div>
      ) : (
        <div className="space-y-4">
          {bugFindings.map((finding) => (
            <FindingCard
              key={finding.id}
              finding={finding}
              evidenceTrail={evidenceByFindingId.get(finding.id)}
              onProve={(id) => proveMutation.mutate(id)}
              proveResult={proofResults[finding.id]}
              isProving={provingId === finding.id}
              onFixPreview={(id) => fixPreviewMutation.mutate(id)}
              fixPreviewResult={fixPreviewResults[finding.id]}
              isGeneratingFix={generatingFixId === finding.id}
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
