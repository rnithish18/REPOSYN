import React, { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BarChart3, Download, FileJson, FileText } from "lucide-react";
import {
  fetchAnalyticsSummary,
  fetchRepositories,
  fetchRepositoryArchitecture,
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
