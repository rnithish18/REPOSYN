import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Editor from "@monaco-editor/react";
import {
  CheckCircle2,
  Copy,
  Download,
  FlaskConical,
  ShieldCheck,
  Wand2,
  XCircle,
} from "lucide-react";
import {
  extractApiError,
  fetchJobTests,
  fetchRepositories,
  fetchRepositoryJobs,
  fetchRepositorySymbols,
  generateJobTests,
} from "../services/api";
import { useAuthStore } from "../store/authStore";

export const TestsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { selectedRepoId, setSelectedRepoId, activeJobId, setActiveJobId } = useAuthStore();
  const [selectedTarget, setSelectedTarget] = useState("");
  const [copiedId, setCopiedId] = useState<string | null>(null);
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

  const symbolsQuery = useQuery({
    queryKey: ["repo-symbols", activeRepo?.id],
    queryFn: () => fetchRepositorySymbols(activeRepo!.id),
    enabled: Boolean(activeRepo?.id),
  });

  const testsQuery = useQuery({
    queryKey: ["job-tests", activeJobId],
    queryFn: () => fetchJobTests(activeJobId!),
    enabled: Boolean(activeJobId),
  });

  const generateMutation = useMutation({
    mutationFn: () => {
      if (!activeJobId) throw new Error("Select or run an analysis job first.");
      if (!selectedTarget) return generateJobTests(activeJobId, {});
      const [file_path, function_name] = selectedTarget.split("::");
      return generateJobTests(activeJobId, { file_path, function_name });
    },
    onSuccess: () => {
      setErrorMsg(null);
      queryClient.invalidateQueries({ queryKey: ["job-tests", activeJobId] });
      queryClient.invalidateQueries({ queryKey: ["analytics-summary"] });
    },
    onError: (err) => setErrorMsg(extractApiError(err)),
  });

  const testableSymbols = (symbolsQuery.data?.items ?? []).filter(
    (s) => s.kind === "function" || s.kind === "method"
  );
  const tests = testsQuery.data?.items ?? [];

  const handleCopy = async (id: string, code: string) => {
    try {
      await navigator.clipboard.writeText(code);
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 2000);
    } catch {
      // Clipboard API restricted
    }
  };

  const handleExport = (fnName: string, lang: string, code: string) => {
    const ext = lang === "python" ? "py" : "test.js";
    const blob = new Blob([code], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `test_${fnName.replace(/[^A-Za-z0-9_]/g, "_")}.${ext}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <FlaskConical size={20} className="text-[#c7ff35]" />
          <div>
            <h1 className="font-display text-xl font-bold text-white">Test Generation</h1>
            <p className="text-xs text-[#aab2b9]">
              Generate pytest and Vitest unit tests covering boundary, invalid-input, and exception cases.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={activeRepo?.id ?? ""}
            onChange={(e) => {
              setSelectedRepoId(e.target.value);
              setSelectedTarget("");
            }}
            className="px-3 py-2 rounded-lg bg-[#090b0d] border border-[#222933] text-xs text-white"
          >
            {repos.map((r) => (
              <option key={r.id} value={r.id}>
                {r.owner}/{r.name}
              </option>
            ))}
          </select>

          <select
            value={selectedTarget}
            onChange={(e) => setSelectedTarget(e.target.value)}
            className="px-3 py-2 rounded-lg bg-[#090b0d] border border-[#222933] text-xs text-white max-w-xs"
          >
            <option value="">Auto-select top functions</option>
            {testableSymbols.map((s) => (
              <option key={`${s.file_path}::${s.name}`} value={`${s.file_path}::${s.name}`}>
                {s.file_path} :: {s.name}
              </option>
            ))}
          </select>

          <button
            type="button"
            disabled={!activeJobId || generateMutation.isPending}
            onClick={() => generateMutation.mutate()}
            className="px-4 py-2 rounded-lg bg-[#ff7a18] hover:bg-[#ff8c38] disabled:opacity-50 text-[#090b0d] text-xs font-semibold inline-flex items-center gap-1.5"
          >
            <Wand2 size={14} />
            <span>{generateMutation.isPending ? "Generating..." : "Generate Tests"}</span>
          </button>
        </div>
      </div>

      <div className="p-3.5 rounded-xl bg-[#11161c] border border-[#222933] flex items-center gap-2.5 text-xs text-[#aab2b9]">
        <ShieldCheck size={15} className="text-[#c7ff35] shrink-0" />
        <span>
          Generated tests are syntax-validated on the server with Python AST / Tree-sitter and are never executed on the main API server.
        </span>
      </div>

      {errorMsg && (
        <div className="p-3 rounded-lg bg-[#ff7a18]/10 border border-[#ff7a18]/40 text-xs text-[#ffb380]">
          {errorMsg}
        </div>
      )}

      {!activeJobId ? (
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-8 text-center text-sm text-[#aab2b9]">
          Run an analysis job first so Test Architect can inspect parsed functions and generate tests.
        </div>
      ) : tests.length === 0 ? (
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-8 text-center text-sm text-[#aab2b9]">
          No generated test suites yet. Select a function above and click Generate Tests.
        </div>
      ) : (
        <div className="space-y-5">
          {tests.map((item) => (
            <div
              key={item.id}
              className="rounded-xl bg-[#0f1318] border border-[#222933] overflow-hidden"
            >
              <div className="px-5 py-3.5 border-b border-[#222933] flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2.5">
                  <span className="font-mono-code text-sm font-semibold text-white">
                    {item.file_path} :: {item.function_name}
                  </span>
                  <span className="px-2 py-0.5 rounded bg-[#141a21] border border-[#222933] text-[11px] font-mono-code text-[#c7ff35]">
                    {item.framework}
                  </span>
                  <span
                    className={`inline-flex items-center gap-1 px-2 py-0.5 rounded border text-[11px] font-mono-code ${
                      item.validation_status === "syntax_valid"
                        ? "bg-[#c7ff35]/15 border-[#c7ff35]/40 text-[#c7ff35]"
                        : "bg-red-500/15 border-red-500/40 text-red-400"
                    }`}
                  >
                    {item.validation_status === "syntax_valid" ? (
                      <CheckCircle2 size={12} />
                    ) : (
                      <XCircle size={12} />
                    )}
                    <span>{item.validation_status}</span>
                  </span>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => handleCopy(item.id, item.test_code)}
                    className="px-3 py-1.5 rounded-lg bg-[#141a21] border border-[#222933] hover:border-[#323c4a] text-xs text-[#aab2b9] hover:text-white inline-flex items-center gap-1.5"
                  >
                    <Copy size={13} />
                    <span>{copiedId === item.id ? "Copied" : "Copy"}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleExport(item.function_name, item.language, item.test_code)}
                    className="px-3 py-1.5 rounded-lg bg-[#141a21] border border-[#222933] hover:border-[#c7ff35]/60 text-xs text-[#c7ff35] inline-flex items-center gap-1.5"
                  >
                    <Download size={13} />
                    <span>Export</span>
                  </button>
                </div>
              </div>

              {item.edge_cases.length > 0 && (
                <div className="px-5 py-3 border-b border-[#222933] bg-[#0b0e12] text-xs text-[#aab2b9]">
                  <span className="font-semibold text-white mr-2">Edge cases covered:</span>
                  {item.edge_cases.join(" • ")}
                </div>
              )}

              <div className="h-[260px]">
                <Editor
                  height="260px"
                  theme="vs-dark"
                  language={item.language === "python" ? "python" : "javascript"}
                  value={item.test_code}
                  options={{
                    readOnly: true,
                    minimap: { enabled: false },
                    fontSize: 12,
                    fontFamily: "JetBrains Mono, monospace",
                    scrollBeyondLastLine: false,
                  }}
                />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
