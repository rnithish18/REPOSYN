import React, { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Editor from "@monaco-editor/react";
import { FileCode2, GitBranch, Search } from "lucide-react";
import {
  extractApiError,
  fetchRepositories,
  fetchRepositoryFileContent,
  fetchRepositoryFiles,
  indexRepository,
  switchRepositoryBranch,
} from "../services/api";
import { useAuthStore } from "../store/authStore";

function monacoLanguage(lang: string): string {
  switch (lang) {
    case "python":
      return "python";
    case "javascript":
      return "javascript";
    case "typescript":
      return "typescript";
    case "json":
      return "json";
    case "yaml":
      return "yaml";
    case "markdown":
      return "markdown";
    case "html":
      return "html";
    case "css":
      return "css";
    case "sql":
      return "sql";
    case "shell":
      return "shell";
    default:
      return "plaintext";
  }
}

export const ExplorerPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { selectedRepoId, setSelectedRepoId } = useAuthStore();
  const [search, setSearch] = useState("");
  const [selectedPath, setSelectedPath] = useState<string | null>(null);
  const [branchFeedback, setBranchFeedback] = useState<string | null>(null);

  const reposQuery = useQuery({
    queryKey: ["repositories"],
    queryFn: fetchRepositories,
  });

  const repos = reposQuery.data?.items ?? [];

  useEffect(() => {
    if (!selectedRepoId && repos.length > 0) {
      setSelectedRepoId(repos[0].id);
    }
  }, [repos, selectedRepoId, setSelectedRepoId]);

  const activeRepo = useMemo(
    () => repos.find((r) => r.id === selectedRepoId) ?? repos[0] ?? null,
    [repos, selectedRepoId]
  );

  const filesQuery = useQuery({
    queryKey: ["repo-files", activeRepo?.id, search],
    queryFn: () =>
      fetchRepositoryFiles(activeRepo!.id, {
        search: search.trim() || undefined,
      }),
    enabled: Boolean(activeRepo?.id),
  });

  const files = filesQuery.data?.items ?? [];

  useEffect(() => {
    if (files.length > 0 && (!selectedPath || !files.some((f) => f.file_path === selectedPath))) {
      setSelectedPath(files[0].file_path);
    } else if (files.length === 0) {
      setSelectedPath(null);
    }
  }, [files, selectedPath]);

  const fileContentQuery = useQuery({
    queryKey: ["repo-file-content", activeRepo?.id, selectedPath],
    queryFn: () => fetchRepositoryFileContent(activeRepo!.id, selectedPath!),
    enabled: Boolean(activeRepo?.id && selectedPath),
  });

  const branchMutation = useMutation({
    mutationFn: ({ repoId, branch }: { repoId: string; branch: string }) =>
      switchRepositoryBranch(repoId, branch),
    onSuccess: async (updated) => {
      setBranchFeedback(`Switched to branch "${updated.branch}". Re-indexing files...`);
      await indexRepository(updated.id);
      queryClient.invalidateQueries({ queryKey: ["repositories"] });
      queryClient.invalidateQueries({ queryKey: ["repo-files", updated.id] });
    },
    onError: (err) => setBranchFeedback(extractApiError(err)),
  });

  if (repos.length === 0) {
    return (
      <div className="max-w-3xl mx-auto rounded-xl bg-[#0f1318] border border-[#222933] p-8 text-center">
        <FileCode2 size={28} className="mx-auto text-[#ff7a18] mb-3" />
        <h1 className="font-display text-lg font-bold text-white">No Repository Selected</h1>
        <p className="mt-2 text-sm text-[#aab2b9]">
          Connect and index a GitHub repository on the Dashboard first to explore its files.
        </p>
      </div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto space-y-4">
      {/* Top Toolbar */}
      <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <div>
            <label className="block text-[11px] text-[#6f7883] mb-1">Repository</label>
            <select
              value={activeRepo?.id ?? ""}
              onChange={(e) => {
                setSelectedRepoId(e.target.value);
                setSelectedPath(null);
              }}
              className="px-3 py-1.5 rounded-lg bg-[#090b0d] border border-[#222933] text-sm text-white focus:outline-none focus:border-[#ff7a18]"
            >
              {repos.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.owner}/{r.name}
                </option>
              ))}
            </select>
          </div>

          {activeRepo && (
            <div>
              <label className="block text-[11px] text-[#6f7883] mb-1">Branch</label>
              <div className="flex items-center gap-1.5">
                <GitBranch size={14} className="text-[#c7ff35]" />
                <select
                  value={activeRepo.branch}
                  disabled={branchMutation.isPending}
                  onChange={(e) =>
                    branchMutation.mutate({ repoId: activeRepo.id, branch: e.target.value })
                  }
                  className="px-3 py-1.5 rounded-lg bg-[#090b0d] border border-[#222933] text-sm text-white focus:outline-none focus:border-[#ff7a18]"
                >
                  {activeRepo.available_branches.map((b) => (
                    <option key={b} value={b}>
                      {b}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          )}
        </div>

        {activeRepo && (
          <div className="text-xs font-mono-code text-[#aab2b9] flex flex-wrap gap-3">
            <span>Status: <strong className="text-[#c7ff35]">{activeRepo.indexing_status}</strong></span>
            <span>{activeRepo.file_count} files</span>
            {activeRepo.commit_sha && <span>commit {activeRepo.commit_sha.slice(0, 7)}</span>}
          </div>
        )}
      </div>

      {branchFeedback && (
        <div className="p-3 rounded-lg bg-[#11161c] border border-[#222933] text-xs text-[#c7ff35]">
          {branchFeedback}
        </div>
      )}

      {/* Split Explorer + Monaco Source Viewer */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 min-h-[620px]">
        <div className="lg:col-span-4 rounded-xl bg-[#0f1318] border border-[#222933] flex flex-col overflow-hidden">
          <div className="p-3 border-b border-[#222933]">
            <div className="relative">
              <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-[#6f7883]" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter file paths..."
                className="w-full pl-8 pr-3 py-2 rounded-lg bg-[#090b0d] border border-[#222933] text-xs text-white placeholder-[#6f7883] focus:outline-none focus:border-[#ff7a18]"
              />
            </div>
          </div>

          <div className="flex-1 overflow-y-auto divide-y divide-[#1a2029]">
            {files.length === 0 ? (
              <div className="p-6 text-center text-xs text-[#6f7883]">
                {activeRepo?.indexing_status === "pending"
                  ? "This repository hasn't been indexed yet. Click Index Files on the Dashboard."
                  : "No matching indexed files found."}
              </div>
            ) : (
              files.map((file) => {
                const active = file.file_path === selectedPath;
                return (
                  <button
                    key={file.id}
                    type="button"
                    onClick={() => setSelectedPath(file.file_path)}
                    className={`w-full text-left px-3.5 py-2.5 flex items-center justify-between gap-2 text-xs transition-colors ${
                      active
                        ? "bg-[#ff7a18]/12 text-[#ff7a18]"
                        : "text-[#aab2b9] hover:bg-[#141a21] hover:text-white"
                    }`}
                  >
                    <span className="font-mono-code truncate">{file.file_path}</span>
                    <span className="px-1.5 py-0.5 rounded bg-[#141a21] border border-[#222933] text-[10px] font-mono-code text-[#c7ff35] shrink-0">
                      {file.language}
                    </span>
                  </button>
                );
              })
            )}
          </div>
        </div>

        <div className="lg:col-span-8 rounded-xl bg-[#0f1318] border border-[#222933] flex flex-col overflow-hidden">
          {fileContentQuery.data ? (
            <>
              <div className="px-4 py-3 border-b border-[#222933] flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-mono-code text-white font-medium">
                  {fileContentQuery.data.file_path}
                </span>
                <div className="flex items-center gap-3 font-mono-code text-[#6f7883]">
                  <span>{fileContentQuery.data.language}</span>
                  <span>{fileContentQuery.data.line_count} lines</span>
                  <span>{fileContentQuery.data.size_bytes} bytes</span>
                </div>
              </div>
              <div className="flex-1 min-h-[540px]">
                <Editor
                  height="560px"
                  theme="vs-dark"
                  language={monacoLanguage(fileContentQuery.data.language)}
                  value={fileContentQuery.data.content}
                  options={{
                    readOnly: true,
                    minimap: { enabled: false },
                    fontSize: 13,
                    fontFamily: "JetBrains Mono, monospace",
                    scrollBeyondLastLine: false,
                  }}
                />
              </div>
            </>
          ) : (
            <div className="flex-1 flex items-center justify-center p-8 text-sm text-[#6f7883]">
              {fileContentQuery.isLoading
                ? "Loading source file..."
                : "Select an indexed file from the tree to inspect its source."}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
