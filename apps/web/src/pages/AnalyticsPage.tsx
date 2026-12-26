import React, { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Activity, BarChart3, Download, FileJson, FileText, GitCommitHorizontal, GitCompare } from "lucide-react";
import {
  compareRepositoryScans,
  fetchAnalyticsSummary,
  fetchRepositories,
  fetchRepositoryArchitecture,
  fetchRepositoryEvolution,
  fetchRepositoryHealthScore,
  fetchRepositoryJobs,
  fetchRepositoryReport,
} from "../services/api";
import { useAuthStore } from "../store/authStore";

const SEVERITY_COLORS: Record<string, string> = {
  critical: "#ef4444",
  high: "#ff7a18",
  medium: "#f59e0b",
  low: "#c7ff35",
  info: "#aab2b9",
};

export const AnalyticsPage: React.FC = () => {
  const { selectedRepoId, setSelectedRepoId } = useAuthStore();
  const [exportStatus, setExportStatus] = useState<string | null>(null);
  const [baseJobId, setBaseJobId] = useState("");
  const [targetJobId, setTargetJobId] = useState("");
  const [compareTab, setCompareTab] = useState<"new" | "resolved" | "unchanged">("new");

  const analyticsQuery = useQuery({
    queryKey: ["analytics-summary"],
    queryFn: fetchAnalyticsSummary,
  });

  const reposQuery = useQuery({
    queryKey: ["repositories"],
    queryFn: fetchRepositories,
  });

  const repos = reposQuery.data?.items ?? [];

  useEffect(() => {
    if (!selectedRepoId && repos.length > 0) setSelectedRepoId(repos[0].id);
  }, [repos, selectedRepoId, setSelectedRepoId]);

  const activeRepo = repos.find((r) => r.id === selectedRepoId) ?? repos[0] ?? null;

  const archQuery = useQuery({
    queryKey: ["repo-architecture", activeRepo?.id],
    queryFn: () => fetchRepositoryArchitecture(activeRepo!.id),
    enabled: Boolean(activeRepo?.id),
  });

  const healthQuery = useQuery({
    queryKey: ["repo-health-score", activeRepo?.id],
    queryFn: () => fetchRepositoryHealthScore(activeRepo!.id),
    enabled: Boolean(activeRepo?.id),
  });

  const repoJobsQuery = useQuery({
    queryKey: ["repo-jobs", activeRepo?.id],
    queryFn: () => fetchRepositoryJobs(activeRepo!.id),
    enabled: Boolean(activeRepo?.id),
  });
  const repoJobs = repoJobsQuery.data?.items ?? [];

  useEffect(() => {
    if (repoJobs.length >= 2) {
      setTargetJobId((prev) =>
        prev && repoJobs.some((j) => j.id === prev) ? prev : repoJobs[0].id
      );
      setBaseJobId((prev) =>
        prev && repoJobs.some((j) => j.id === prev) ? prev : repoJobs[1].id
      );
    } else {
      setBaseJobId("");
      setTargetJobId("");
    }
  }, [repoJobs]);

  const compareQuery = useQuery({
    queryKey: ["repo-compare", activeRepo?.id, baseJobId, targetJobId],
    queryFn: () => compareRepositoryScans(activeRepo!.id, baseJobId, targetJobId),
    enabled: Boolean(activeRepo?.id && baseJobId && targetJobId && baseJobId !== targetJobId),
  });

  const evolutionQuery = useQuery({
    queryKey: ["repo-evolution", activeRepo?.id],
    queryFn: () => fetchRepositoryEvolution(activeRepo!.id),
    enabled: Boolean(activeRepo?.id),
  });

  const handleDownloadReport = async (format: "json" | "markdown") => {
    if (!activeRepo) return;
    setExportStatus(`Generating ${format.toUpperCase()} report...`);
    try {
      const data = await fetchRepositoryReport(activeRepo.id, format);
      const content =
        format === "json" ? JSON.stringify(data, null, 2) : String(data);
      const ext = format === "json" ? "json" : "md";
      const mime = format === "json" ? "application/json" : "text/markdown";
      const blob = new Blob([content], { type: `${mime};charset=utf-8` });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${activeRepo.owner}-${activeRepo.name}-report.${ext}`;
      a.click();
      URL.revokeObjectURL(url);
      setExportStatus(`Exported ${activeRepo.owner}-${activeRepo.name}-report.${ext}`);
    } catch {
      setExportStatus("Unable to export report right now.");
    }
  };

  const analytics = analyticsQuery.data;
  const severityData = Object.entries(analytics?.severity_breakdown ?? {}).map(
    ([name, count]) => ({ name: name.toUpperCase(), key: name, count })
  );
  const categoryData = Object.entries(analytics?.category_breakdown ?? {})
    .slice(0, 8)
    .map(([name, count]) => ({ name, count }));

  const archOverview = (archQuery.data?.architecture as { overview?: string; architecture_summary?: string }) || {};

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <BarChart3 size={20} className="text-[#ff7a18]" />
          <div>
            <h1 className="font-display text-xl font-bold text-white">Analytics & Reports</h1>
            <p className="text-xs text-[#aab2b9]">
              Metrics computed strictly from stored analysis jobs, findings, and repository metadata.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {repos.length > 0 && (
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
          )}
          <button
            type="button"
            disabled={!activeRepo}
            onClick={() => handleDownloadReport("json")}
            className="px-3.5 py-2 rounded-lg bg-[#141a21] border border-[#222933] hover:border-[#ff7a18]/60 disabled:opacity-50 text-xs font-medium text-white inline-flex items-center gap-1.5"
          >
            <FileJson size={14} className="text-[#ff7a18]" />
            <span>Export JSON</span>
          </button>
          <button
            type="button"
            disabled={!activeRepo}
            onClick={() => handleDownloadReport("markdown")}
            className="px-3.5 py-2 rounded-lg bg-[#ff7a18] hover:bg-[#ff8c38] disabled:opacity-50 text-[#090b0d] text-xs font-semibold inline-flex items-center gap-1.5"
          >
            <FileText size={14} />
            <span>Export Markdown</span>
          </button>
        </div>
      </div>

      {exportStatus && (
        <div className="p-3 rounded-lg bg-[#11161c] border border-[#222933] text-xs text-[#c7ff35] inline-flex items-center gap-2">
          <Download size={14} />
          <span>{exportStatus}</span>
        </div>
      )}

      {/* Repository Health Score & Trend */}
      {activeRepo && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Activity size={16} className="text-[#c7ff35]" />
                <h2 className="font-display text-sm font-semibold text-white">
                  Repository Health Score (0–100)
                </h2>
              </div>
              {healthQuery.data?.current_score !== null &&
                healthQuery.data?.current_score !== undefined && (
                  <span className="font-display text-2xl font-bold text-[#c7ff35]">
                    {healthQuery.data.current_score}
                    <span className="text-xs text-[#6f7883] font-normal"> / 100</span>
                  </span>
                )}
            </div>

            {healthQuery.isLoading ? (
              <p className="text-xs text-[#aab2b9]">Computing health score from stored data...</p>
            ) : !healthQuery.data || healthQuery.data.scan_count === 0 ? (
              <p className="text-xs text-[#6f7883]">
                No completed scans stored yet for this repository.
              </p>
            ) : (
              <>
                {healthQuery.data.breakdown && (
                  <div className="grid grid-cols-3 gap-2 text-xs">
                    <div className="p-2.5 rounded-lg bg-[#090b0d] border border-[#222933]">
                      <div className="text-[10px] text-[#6f7883]">Severity Penalty</div>
                      <div className="font-mono-code text-[#ff7a18] font-semibold">
                        -{healthQuery.data.breakdown.severity_penalty}
                      </div>
                      <div className="text-[10px] text-[#aab2b9]">
                        {healthQuery.data.breakdown.open_findings} open
                      </div>
                    </div>
                    <div className="p-2.5 rounded-lg bg-[#090b0d] border border-[#222933]">
                      <div className="text-[10px] text-[#6f7883]">Complexity</div>
                      <div className="font-mono-code text-amber-300 font-semibold">
                        -{healthQuery.data.breakdown.complexity_penalty}
                      </div>
                      <div className="text-[10px] text-[#aab2b9]">
                        {healthQuery.data.breakdown.complex_functions} complex fn
                      </div>
                    </div>
                    <div className="p-2.5 rounded-lg bg-[#090b0d] border border-[#222933]">
                      <div className="text-[10px] text-[#6f7883]">Test Gap</div>
                      <div className="font-mono-code text-white font-semibold">
                        -{healthQuery.data.breakdown.coverage_gap_penalty}
                      </div>
                      <div className="text-[10px] text-[#aab2b9]">
                        {healthQuery.data.breakdown.test_suggestions}/
                        {healthQuery.data.breakdown.total_functions} fn
                      </div>
                    </div>
                  </div>
                )}
                <div className="p-2.5 rounded-lg bg-[#090b0d] border border-[#1d242d] text-[11px] font-mono-code text-[#aab2b9]">
                  <span className="text-[#c7ff35]">Formula: </span>
                  {healthQuery.data.formula}
                </div>
              </>
            )}
          </div>

          <div className="lg:col-span-2 rounded-xl bg-[#0f1318] border border-[#222933] p-5">
            <div className="flex items-center justify-between mb-3">
              <h2 className="font-display text-sm font-semibold text-white">
                Health Score Trend Across Stored Scans
              </h2>
              <span className="text-[11px] font-mono-code text-[#6f7883]">
                {healthQuery.data?.scan_count ?? 0} scan(s)
              </span>
            </div>
            {!healthQuery.data || healthQuery.data.trend.length === 0 ? (
              <div className="h-52 flex items-center justify-center text-xs text-[#6f7883]">
                Run at least one analysis scan to record health history.
              </div>
            ) : healthQuery.data.trend.length === 1 ? (
              <div className="h-52 flex flex-col items-center justify-center text-center gap-2 px-4">
                <span className="font-display text-3xl font-bold text-[#c7ff35]">
                  {healthQuery.data.trend[0].score} / 100
                </span>
                <p className="text-xs text-[#aab2b9]">
                  1 stored scan ({new Date(healthQuery.data.trend[0].created_at).toLocaleString()}).
                  Run a second scan to plot a multi-scan trend line (no synthetic placeholders).
                </p>
              </div>
            ) : (
              <div className="h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart
                    data={healthQuery.data.trend.map((pt, idx) => ({
                      label: `Scan ${idx + 1}`,
                      score: pt.score,
                      open_findings: pt.open_findings,
                    }))}
                  >
                    <CartesianGrid stroke="#1d242e" strokeDasharray="3 3" />
                    <XAxis dataKey="label" stroke="#aab2b9" fontSize={11} />
                    <YAxis domain={[0, 100]} stroke="#aab2b9" fontSize={11} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#090b0d",
                        borderColor: "#222933",
                        color: "#f4f6f7",
                        fontSize: "12px",
                      }}
                    />
                    <Line
                      type="monotone"
                      dataKey="score"
                      stroke="#c7ff35"
                      strokeWidth={2}
                      dot={{ r: 4, fill: "#ff7a18" }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Scan Comparison */}
      {activeRepo && (
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <GitCompare size={17} className="text-[#ff7a18]" />
              <h2 className="font-display text-base font-semibold text-white">
                Scan Comparison
              </h2>
            </div>

            {repoJobs.length >= 2 && (
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <select
                  value={baseJobId}
                  onChange={(e) => setBaseJobId(e.target.value)}
                  className="px-3 py-1.5 rounded-lg bg-[#090b0d] border border-[#222933] text-white"
                >
                  {repoJobs.map((j) => (
                    <option key={j.id} value={j.id}>
                      Base: {new Date(j.created_at).toLocaleString()} ({j.status})
                    </option>
                  ))}
                </select>
                <span className="text-[#6f7883]">vs</span>
                <select
                  value={targetJobId}
                  onChange={(e) => setTargetJobId(e.target.value)}
                  className="px-3 py-1.5 rounded-lg bg-[#090b0d] border border-[#222933] text-white"
                >
                  {repoJobs.map((j) => (
                    <option key={j.id} value={j.id}>
                      Target: {new Date(j.created_at).toLocaleString()} ({j.status})
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>

          {repoJobs.length < 2 ? (
            <p className="text-xs text-[#6f7883]">
              Run another scan to compare ({repoJobs.length} scan stored for {activeRepo.owner}/{activeRepo.name}).
            </p>
          ) : baseJobId === targetJobId ? (
            <p className="text-xs text-amber-300">Select two different scans to compare.</p>
          ) : compareQuery.isLoading ? (
            <p className="text-xs text-[#aab2b9]">Comparing stored scan findings...</p>
          ) : compareQuery.data && !compareQuery.data.comparable ? (
            <p className="text-xs text-[#6f7883]">
              {compareQuery.data.message || "Run another scan to compare"}
            </p>
          ) : compareQuery.data ? (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                {(
                  [
                    ["new", `New (${compareQuery.data.new_count})`, "text-[#ff7a18]"],
                    ["resolved", `Resolved (${compareQuery.data.resolved_count})`, "text-[#c7ff35]"],
                    ["unchanged", `Unchanged (${compareQuery.data.unchanged_count})`, "text-[#aab2b9]"],
                  ] as const
                ).map(([key, label, color]) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setCompareTab(key)}
                    className={`px-3 py-1.5 rounded-lg border font-mono-code ${
                      compareTab === key
                        ? "bg-[#141a21] border-[#ff7a18]/60 " + color
                        : "bg-[#090b0d] border-[#222933] text-[#6f7883]"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>

              {(() => {
                const items =
                  compareTab === "new"
                    ? compareQuery.data.new_findings
                    : compareTab === "resolved"
                    ? compareQuery.data.resolved_findings
                    : compareQuery.data.unchanged_findings;
                if (items.length === 0) {
                  return (
                    <p className="text-xs text-[#6f7883]">
                      No {compareTab} findings between these two scans.
                    </p>
                  );
                }
                return (
                  <div className="divide-y divide-[#222933] rounded-lg border border-[#222933] bg-[#090b0d]">
                    {items.slice(0, 25).map((item) => (
                      <div
                        key={item.id}
                        className="px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs"
                      >
                        <div>
                          <span className="font-semibold text-white">{item.title}</span>
                          <span className="ml-2 font-mono-code text-[#6f7883]">
                            {item.file_path}
                            {item.line_start ? `:${item.line_start}` : ""}
                          </span>
                        </div>
                        <span className="font-mono-code text-[11px] text-[#c7ff35]">
                          {item.severity} · {item.scanner_source}
                        </span>
                      </div>
                    ))}
                  </div>
                );
              })()}
            </div>
          ) : null}
        </div>
      )}

      {/* Evolution Timeline: GitHub Commits, Most-Changed Files & Recurring Findings */}
      {activeRepo && (
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <GitCommitHorizontal size={17} className="text-[#c7ff35]" />
              <h2 className="font-display text-base font-semibold text-white">
                Evolution Timeline & Hotspots
              </h2>
            </div>
            <span className="font-mono-code text-[11px] text-[#6f7883]">
              branch {evolutionQuery.data?.branch ?? activeRepo.branch} · {evolutionQuery.data?.scan_count ?? 0} scan(s)
            </span>
          </div>

          {evolutionQuery.isLoading ? (
            <p className="text-xs text-[#aab2b9]">Loading commit history and recurring findings...</p>
          ) : evolutionQuery.data ? (
            <div className="space-y-4">
              {evolutionQuery.data.github_notice && (
                <div className="p-2.5 rounded-lg bg-[#090b0d] border border-amber-500/30 text-xs text-amber-300">
                  {evolutionQuery.data.github_notice}
                </div>
              )}

              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 text-xs">
                <div className="rounded-lg bg-[#090b0d] border border-[#222933] p-3.5 space-y-2">
                  <h3 className="font-semibold text-white">Recent GitHub Commits</h3>
                  {evolutionQuery.data.commits.length === 0 ? (
                    <p className="text-[#6f7883]">No commits retrieved.</p>
                  ) : (
                    <div className="space-y-2 max-h-60 overflow-y-auto">
                      {evolutionQuery.data.commits.map((c) => (
                        <div key={c.sha} className="border-b border-[#1b222c] pb-1.5 last:border-0">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono-code text-[#c7ff35]">{c.sha}</span>
                            <span className="text-[10px] text-[#6f7883]">{c.author}</span>
                          </div>
                          <p className="text-[#f4f6f7] truncate">{c.message}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="rounded-lg bg-[#090b0d] border border-[#222933] p-3.5 space-y-2">
                  <h3 className="font-semibold text-white">Most-Changed Files (GitHub)</h3>
                  {evolutionQuery.data.most_changed_files.length === 0 ? (
                    <p className="text-[#6f7883]">No file churn data available.</p>
                  ) : (
                    <div className="space-y-1.5 max-h-60 overflow-y-auto">
                      {evolutionQuery.data.most_changed_files.map((mf) => (
                        <div key={mf.file_path} className="flex items-center justify-between gap-2">
                          <span className="font-mono-code text-[#f4f6f7] truncate">{mf.file_path}</span>
                          <span className="font-mono-code text-[#ff7a18] shrink-0">
                            {mf.commit_touches}x ({mf.total_changes} ln)
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="rounded-lg bg-[#090b0d] border border-[#222933] p-3.5 space-y-2">
                  <h3 className="font-semibold text-white">Files with Recurring Findings</h3>
                  {evolutionQuery.data.recurring_finding_files.length === 0 ? (
                    <p className="text-[#6f7883]">No stored findings recorded yet.</p>
                  ) : (
                    <div className="space-y-1.5 max-h-60 overflow-y-auto">
                      {evolutionQuery.data.recurring_finding_files.map((rf) => (
                        <div key={rf.file_path} className="flex items-center justify-between gap-2">
                          <span className="font-mono-code text-[#f4f6f7] truncate">{rf.file_path}</span>
                          <span className="font-mono-code text-[#c7ff35] shrink-0">
                            {rf.scan_occurrences} scan(s) · {rf.total_findings}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          ) : null}
        </div>
      )}

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5">
          <h2 className="font-display text-sm font-semibold text-white mb-4">
            Findings by Severity
          </h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={severityData}>
                <CartesianGrid stroke="#1d242e" strokeDasharray="3 3" />
                <XAxis dataKey="name" stroke="#aab2b9" fontSize={11} />
                <YAxis stroke="#aab2b9" fontSize={11} allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#090b0d",
                    borderColor: "#222933",
                    color: "#f4f6f7",
                    fontSize: "12px",
                  }}
                />
                <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                  {severityData.map((entry) => (
                    <Cell
                      key={entry.key}
                      fill={SEVERITY_COLORS[entry.key] || "#ff7a18"}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5">
          <h2 className="font-display text-sm font-semibold text-white mb-4">
            Findings by Category
          </h2>
          {categoryData.length === 0 ? (
            <div className="h-64 flex items-center justify-center text-xs text-[#6f7883]">
              No findings recorded yet.
            </div>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={categoryData}>
                  <CartesianGrid stroke="#1d242e" strokeDasharray="3 3" />
                  <XAxis dataKey="name" stroke="#aab2b9" fontSize={10} />
                  <YAxis stroke="#aab2b9" fontSize={11} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#090b0d",
                      borderColor: "#222933",
                      color: "#f4f6f7",
                      fontSize: "12px",
                    }}
                  />
                  <Bar dataKey="count" fill="#c7ff35" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Architecture Summary */}
      {activeRepo && (archOverview.overview || archOverview.architecture_summary) && (
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 space-y-2">
          <h2 className="font-display text-base font-semibold text-white">
            Architecture Summary — {activeRepo.owner}/{activeRepo.name}
          </h2>
          {archOverview.overview && (
            <p className="text-sm text-[#f4f6f7]">{archOverview.overview}</p>
          )}
          {archOverview.architecture_summary && (
            <p className="text-xs text-[#aab2b9]">{archOverview.architecture_summary}</p>
          )}
        </div>
      )}

      {/* Execution History Table */}
      <div className="rounded-xl bg-[#0f1318] border border-[#222933] overflow-hidden">
        <div className="px-5 py-4 border-b border-[#222933]">
          <h2 className="font-display text-base font-semibold text-white">
            Analysis Job History
          </h2>
        </div>
        {!analytics || analytics.recent_jobs.length === 0 ? (
          <div className="p-8 text-center text-xs text-[#6f7883]">
            No completed analysis jobs recorded yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#0b0e12] text-[#6f7883] font-mono-code uppercase">
                <tr>
                  <th className="px-5 py-3">Repository</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3">Provider</th>
                  <th className="px-5 py-3">Findings</th>
                  <th className="px-5 py-3">Duration</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#222933]">
                {analytics.recent_jobs.map((job) => (
                  <tr key={job.id} className="hover:bg-[#12171e]">
                    <td className="px-5 py-3 font-medium text-white">{job.repository}</td>
                    <td className="px-5 py-3 font-mono-code text-[#c7ff35]">{job.status}</td>
                    <td className="px-5 py-3 font-mono-code text-[#aab2b9]">{job.provider_used}</td>
                    <td className="px-5 py-3 font-mono-code text-white">{job.total_findings}</td>
                    <td className="px-5 py-3 font-mono-code text-[#aab2b9]">
                      {job.duration_seconds !== null ? `${job.duration_seconds}s` : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
