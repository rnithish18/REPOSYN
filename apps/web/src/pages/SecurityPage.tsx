import React, { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { Lock, PackageSearch, ShieldAlert, Swords } from "lucide-react";
import { FindingCard } from "../components/FindingCard";
import {
  extractApiError,
  fetchJobEvidenceTrail,
  fetchJobFindings,
  fetchRepositories,
  fetchRepositoryJobs,
  runDependencyScan,
  runSecurityAttackSimulator,
  updateFindingStatus,
} from "../services/api";
import { useAuthStore } from "../store/authStore";
import type { AttackSimulationResponse, DependencyScanResponse } from "../types/api";

export const SecurityPage: React.FC = () => {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { selectedRepoId, setSelectedRepoId, activeJobId, setActiveJobId } = useAuthStore();
  const [severityFilter, setSeverityFilter] = useState("");
  const [scannerFilter, setScannerFilter] = useState("");
  const [depScanResult, setDepScanResult] = useState<DependencyScanResponse | null>(null);
  const [depScanError, setDepScanError] = useState<string | null>(null);
  const [simResult, setSimResult] = useState<AttackSimulationResponse | null>(null);
  const [simError, setSimError] = useState<string | null>(null);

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
    queryKey: ["security-findings", activeJobId, severityFilter],
    queryFn: () =>
      fetchJobFindings(activeJobId!, {
        type: "security",
        severity: severityFilter || undefined,
        limit: 100,
      }),
    enabled: Boolean(activeJobId),
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      updateFindingStatus(id, status),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["security-findings", activeJobId] });
      queryClient.invalidateQueries({ queryKey: ["analytics-summary"] });
    },
  });

  const depScanMutation = useMutation({
    mutationFn: () => runDependencyScan(activeJobId!),
    onMutate: () => setDepScanError(null),
    onSuccess: (res) => {
      setDepScanResult(res);
      queryClient.invalidateQueries({ queryKey: ["security-findings", activeJobId] });
      queryClient.invalidateQueries({ queryKey: ["analytics-summary"] });
    },
    onError: (err) => setDepScanError(extractApiError(err)),
  });

  const simMutation = useMutation({
    mutationFn: () => runSecurityAttackSimulator(),
    onMutate: () => setSimError(null),
    onSuccess: (res) => setSimResult(res),
    onError: (err) => setSimError(extractApiError(err)),
  });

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

  const items = (findingsQuery.data?.items ?? []).filter(
    (f) => !scannerFilter || f.scanner_source === scannerFilter
  );

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <ShieldAlert size={20} className="text-[#c7ff35]" />
          <div>
            <h1 className="font-display text-xl font-bold text-white">Security Analysis</h1>
            <p className="text-xs text-[#aab2b9]">
              Findings from Bandit, detect-secrets, Semgrep, and AST security checks with secrets redacted.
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

          <select
            value={scannerFilter}
            onChange={(e) => setScannerFilter(e.target.value)}
            className="px-3 py-2 rounded-lg bg-[#090b0d] border border-[#222933] text-xs text-white"
          >
            <option value="">All scanners</option>
            <option value="bandit">Bandit</option>
            <option value="detect-secrets">detect-secrets</option>
            <option value="semgrep">Semgrep</option>
            <option value="python_ast_security">AST Security</option>
            <option value="pip-audit">pip-audit</option>
            <option value="npm-audit">npm-audit</option>
          </select>

          <button
            type="button"
            disabled={!activeJobId || depScanMutation.isPending}
            onClick={() => depScanMutation.mutate()}
            className="px-3.5 py-2 rounded-lg bg-[#ff7a18] hover:bg-[#ff8c38] disabled:opacity-50 text-[#090b0d] text-xs font-semibold inline-flex items-center gap-1.5"
          >
            <PackageSearch size={14} />
            <span>
              {depScanMutation.isPending ? "Auditing in Docker..." : "Run Dependency Audit"}
            </span>
          </button>
        </div>
      </div>

      {depScanError && (
        <div className="p-3.5 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-400">
          Dependency audit failed: {depScanError}
        </div>
      )}

      {depScanResult && (
        <div className="p-4 rounded-xl bg-[#0f1318] border border-[#222933] space-y-2 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-3 font-mono-code">
              <span className="text-white font-semibold">Dependency Audit (Docker Sandbox):</span>
              <span className="text-[#c7ff35]">pip-audit: {depScanResult.pip_audit_status}</span>
              <span className="text-[#c7ff35]">npm-audit: {depScanResult.npm_audit_status}</span>
            </div>
            <span className="font-mono-code text-[#aab2b9]">
              {depScanResult.vulnerabilities.length} vulnerability(ies) ·{" "}
              {depScanResult.findings_added} added
            </span>
          </div>
          {depScanResult.notices.length > 0 && (
            <ul className="list-disc list-inside text-amber-300 space-y-1">
              {depScanResult.notices.map((n, i) => (
                <li key={i}>{n}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      <div className="p-3.5 rounded-xl bg-[#11161c] border border-[#222933] flex items-center gap-2.5 text-xs text-[#aab2b9]">
        <Lock size={15} className="text-[#c7ff35] shrink-0" />
        <span>
          Secret values detected in repository code are automatically masked with <code>[REDACTED]</code> before storage, reporting, and LLM inference.
        </span>
      </div>

      {/* Security Attack Simulator (Bundled Sample Apps Only) */}
      <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Swords size={18} className="text-[#ff7a18]" />
            <div>
              <h2 className="font-display text-sm font-semibold text-white">
                Security Attack Simulator (Bundled Sample Apps Only)
              </h2>
              <p className="text-xs text-[#aab2b9]">
                Runs SQL injection, XSS, and Weak Auth demonstrations strictly against bundled sample apps inside an isolated <code>--network=none</code> Docker container. Never targets user repositories or external hosts.
              </p>
            </div>
          </div>
          <button
            type="button"
            disabled={simMutation.isPending}
            onClick={() => simMutation.mutate()}
            className="px-3.5 py-2 rounded-lg bg-[#141a21] border border-[#222933] hover:border-[#ff7a18]/60 text-xs font-semibold text-[#ff7a18] inline-flex items-center gap-1.5"
          >
            <Swords size={13} />
            <span>{simMutation.isPending ? "Simulating in Sandbox..." : "Run Attack Simulator"}</span>
          </button>
        </div>

        {simError && (
          <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-red-400">
            {simError}
          </div>
        )}

        {simResult && (
          <div className="space-y-2.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2 font-mono-code text-[11px]">
              <span className="text-[#c7ff35]">
                Status: {simResult.status} {simResult.container_isolated ? "(isolated container)" : ""}
              </span>
              {simResult.error && <span className="text-amber-300">{simResult.error}</span>}
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {simResult.scenarios.map((sc) => (
                <div key={sc.id} className="p-3 rounded-lg bg-[#090b0d] border border-[#222933] space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-white">{sc.category}</span>
                    <span className="px-1.5 py-0.5 rounded bg-red-500/15 border border-red-500/40 text-red-400 font-mono-code text-[10px] uppercase">
                      {sc.risk_level}
                    </span>
                  </div>
                  <p className="text-[#aab2b9]">{sc.title}</p>
                  <p className="font-mono-code text-[11px] text-[#f4f6f7]">{sc.evidence}</p>
                  <p className="text-[11px] text-[#c7ff35]">Fix: {sc.recommended_fix}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {!activeJobId ? (
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-8 text-center text-sm text-[#aab2b9]">
          Run an analysis job first to review security findings.
        </div>
      ) : findingsQuery.isLoading ? (
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-8 text-center text-sm text-[#aab2b9]">
          Loading security findings...
        </div>
      ) : findingsQuery.isError ? (
        <div className="rounded-xl bg-[#0f1318] border border-red-500/30 p-8 text-center text-sm text-red-400">
          {extractApiError(findingsQuery.error)}
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-8 text-center text-sm text-[#aab2b9]">
          No security findings matched the selected filters.
        </div>
      ) : (
        <div className="space-y-4">
          {items.map((finding) => (
            <FindingCard
              key={finding.id}
              finding={finding}
              evidenceTrail={evidenceByFindingId.get(finding.id)}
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
