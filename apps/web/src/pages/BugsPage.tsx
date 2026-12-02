import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { Bug, Search } from "lucide-react";
import { FindingCard } from "../components/FindingCard";
import {
  fetchJobFindings,
  fetchRepositories,
  fetchRepositoryJobs,
  updateFindingStatus,
} from "../services/api";
import { useAuthStore } from "../store/authStore";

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

      {!activeJobId ? (
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-8 text-center text-sm text-[#aab2b9]">
          Run an analysis job from the Dashboard or AI Agents page to inspect bug findings.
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
