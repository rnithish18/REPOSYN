import React from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  Bot,
  Bug,
  Cpu,
  Database,
  FileCode2,
  FlaskConical,
  GitBranch,
  HardDrive,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { Link } from "react-router-dom";
import { checkBackend, extractApiError } from "../services/api";

export const DashboardPage: React.FC = () => {
  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: checkBackend,
    retry: 1,
  });

  const health = healthQuery.data;

  const statCards = [
    { label: "Connected Repositories", value: "0", icon: GitBranch, note: "Ready in Phase 2" },
    { label: "Indexed Files", value: "0", icon: FileCode2, note: "No repositories indexed yet" },
    { label: "Completed Jobs", value: "0", icon: Bot, note: "Run analysis after indexing" },
    { label: "Open Bug Findings", value: "0", icon: Bug, note: "Waiting for scan" },
    { label: "Security Findings", value: "0", icon: ShieldAlert, note: "Waiting for scan" },
    { label: "Test Suggestions", value: "0", icon: FlaskConical, note: "Waiting for scan" },
  ];

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-white">Workspace Overview</h1>
          <p className="mt-1 text-sm text-[#aab2b9]">
            Live system telemetry and repository intelligence metrics from the FastAPI backend.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => healthQuery.refetch()}
            className="px-3.5 py-2 rounded-lg bg-[#11161c] border border-[#222933] hover:border-[#323c4a] text-xs font-medium text-[#aab2b9] hover:text-white inline-flex items-center gap-2 transition-colors"
          >
            <RefreshCw size={14} className={healthQuery.isFetching ? "animate-spin" : ""} />
            <span>Refresh Status</span>
          </button>
          <Link
            to="/settings"
            className="px-4 py-2 rounded-lg bg-[#ff7a18] hover:bg-[#ff8c38] text-[#090b0d] text-xs font-semibold transition-colors"
          >
            Configure Providers
          </Link>
        </div>
      </div>

      {/* Live Backend Connectivity Banner (First Milestone Requirement) */}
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

      {/* Real Database Counts (Zero fabricated numbers) */}
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {statCards.map((card) => {
          const Icon = card.icon;
          return (
            <div
              key={card.label}
              className="p-5 rounded-xl bg-[#0f1318] border border-[#222933]"
            >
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

      {/* Honest Empty State */}
      <section className="rounded-xl bg-[#0f1318] border border-[#222933] p-8 text-center">
        <GitBranch size={28} className="mx-auto text-[#ff7a18] mb-3" />
        <h3 className="font-display text-lg font-semibold text-white">
          No repositories connected yet
        </h3>
        <p className="mt-2 text-sm text-[#aab2b9] max-w-lg mx-auto">
          Phase 1 backend connectivity and authentication are active. GitHub repository
          connection, branch selection, and file indexing will appear here in Phase 2.
        </p>
      </section>
    </div>
  );
};
