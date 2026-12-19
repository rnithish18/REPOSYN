import React, { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Editor from "@monaco-editor/react";
import {
  AlertTriangle,
  Boxes,
  Code2,
  FileCode2,
  GitBranch,
  Network,
  Radar,
  Search,
} from "lucide-react";
import { ArchitectureDiagramView } from "../components/ArchitectureDiagramView";
import { BlastRadiusView } from "../components/BlastRadiusView";
import { DependencyGraphView } from "../components/DependencyGraphView";
import {
  extractApiError,
  fetchArchitectureDiagram,
  fetchBlastRadius,
  fetchRepositories,
  fetchRepositoryDependencies,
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
  const [selectedSymbol, setSelectedSymbol] = useState<string>("");
  const [activeTab, setActiveTab] = useState<"source" | "dependencies" | "blast-radius" | "architecture">("source");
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

  const depsQuery = useQuery({
    queryKey: ["repo-dependencies", activeRepo?.id],
    queryFn: () => fetchRepositoryDependencies(activeRepo!.id),
    enabled: Boolean(activeRepo?.id && activeTab === "dependencies"),
  });

  const blastQuery = useQuery({
    queryKey: ["repo-blast-radius", activeRepo?.id, selectedPath, selectedSymbol],
    queryFn: () =>
      fetchBlastRadius(activeRepo!.id, selectedPath!, selectedSymbol || undefined),
    enabled: Boolean(activeRepo?.id && selectedPath && activeTab === "blast-radius"),
  });

  const archDiagramQuery = useQuery({
    queryKey: ["repo-arch-diagram", activeRepo?.id],
    queryFn: () => fetchArchitectureDiagram(activeRepo!.id),
    enabled: Boolean(activeRepo?.id && activeTab === "architecture"),
  });

  const branchMutation = useMutation({
    mutationFn: ({ repoId, branch }: { repoId: string; branch: string }) =>
      switchRepositoryBranch(repoId, branch),
    onSuccess: async (updated) => {
      setBranchFeedback(`Switched to branch "${updated.branch}". Re-indexing files...`);
      await indexRepository(updated.id);
      queryClient.invalidateQueries({ queryKey: ["repositories"] });
      queryClient.invalidateQueries({ queryKey: ["repo-files", updated.id] });
      queryClient.invalidateQueries({ queryKey: ["repo-dependencies", updated.id] });
    },
    onError: (err) => setBranchFeedback(extractApiError(err)),
  });

  if (repos.length === 0) {
    return (
      <div className="max-w-3xl mx-auto rounded-xl bg-[#0f1318] border border-[#222933] p-8 text-center">
        <FileCode2 size={28} className="mx-auto text-[#ff7a18] mb-3" />
        <h1 className="font-display text-lg font-bold text-white">No Repository Selected</h1>
        <p className="mt-2 text-sm text-[#aab2b9]">
          Connect and index a GitHub repository on the Dashboard first to explore its files and dependency graph.
        </p>
      </div>
    );
  }

  const symbols = fileContentQuery.data?.symbols;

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

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setActiveTab("source")}
            className={`px-3.5 py-2 rounded-lg text-xs font-medium inline-flex items-center gap-1.5 border transition-colors ${
              activeTab === "source"
                ? "bg-[#ff7a18]/15 border-[#ff7a18]/40 text-[#ff7a18]"
                : "bg-[#141a21] border-[#222933] text-[#aab2b9] hover:text-white"
            }`}
          >
            <Code2 size={14} />
            <span>Source & Symbols</span>
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("dependencies")}
            className={`px-3.5 py-2 rounded-lg text-xs font-medium inline-flex items-center gap-1.5 border transition-colors ${
              activeTab === "dependencies"
                ? "bg-[#c7ff35]/15 border-[#c7ff35]/40 text-[#c7ff35]"
                : "bg-[#141a21] border-[#222933] text-[#aab2b9] hover:text-white"
            }`}
          >
            <Network size={14} />
            <span>Dependency Graph</span>
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("blast-radius")}
            className={`px-3.5 py-2 rounded-lg text-xs font-medium inline-flex items-center gap-1.5 border transition-colors ${
              activeTab === "blast-radius"
                ? "bg-[#ff7a18]/15 border-[#ff7a18]/40 text-[#ff7a18]"
                : "bg-[#141a21] border-[#222933] text-[#aab2b9] hover:text-white"
            }`}
          >
            <Radar size={14} />
            <span>Blast Radius</span>
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("architecture")}
            className={`px-3.5 py-2 rounded-lg text-xs font-medium inline-flex items-center gap-1.5 border transition-colors ${
              activeTab === "architecture"
                ? "bg-[#c7ff35]/15 border-[#c7ff35]/40 text-[#c7ff35]"
                : "bg-[#141a21] border-[#222933] text-[#aab2b9] hover:text-white"
            }`}
          >
            <Boxes size={14} />
            <span>AI Architecture</span>
          </button>
        </div>
      </div>

      {branchFeedback && (
        <div className="p-3 rounded-lg bg-[#11161c] border border-[#222933] text-xs text-[#c7ff35]">
          {branchFeedback}
        </div>
      )}

      {activeTab === "architecture" ? (
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5">
          {archDiagramQuery.isLoading ? (
            <div className="p-8 text-center text-xs text-[#aab2b9]">
              Building architecture diagram from indexed files, imports, and config...
            </div>
          ) : archDiagramQuery.isError ? (
            <div className="p-8 text-center text-xs text-red-400">
              {extractApiError(archDiagramQuery.error)}
            </div>
          ) : archDiagramQuery.data ? (
            <ArchitectureDiagramView diagram={archDiagramQuery.data} />
          ) : null}
        </div>
      ) : activeTab === "blast-radius" ? (
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-white">
                Blast Radius for{" "}
                <span className="font-mono-code text-[#ff7a18]">
                  {selectedPath ?? "No file selected"}
                </span>
              </h2>
              <p className="text-xs text-[#aab2b9]">
                Inspect direct & transitive file dependents and function call sites.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={selectedPath ?? ""}
                onChange={(e) => {
                  setSelectedPath(e.target.value);
                  setSelectedSymbol("");
                }}
                className="px-3 py-1.5 rounded-lg bg-[#090b0d] border border-[#222933] text-xs font-mono-code text-white max-w-[260px]"
              >
                {files.map((f) => (
                  <option key={f.id} value={f.file_path}>
                    {f.file_path}
                  </option>
                ))}
              </select>
              <select
                value={selectedSymbol}
                onChange={(e) => setSelectedSymbol(e.target.value)}
                className="px-3 py-1.5 rounded-lg bg-[#090b0d] border border-[#222933] text-xs font-mono-code text-[#c7ff35]"
              >
                <option value="">All file dependents</option>
                {(symbols?.functions ?? []).map((fn) => (
                  <option key={`fn-${fn.name}-${fn.line_start}`} value={fn.name}>
                    fn: {fn.name}
                  </option>
                ))}
                {(symbols?.classes ?? []).map((cls) => (
                  <option key={`cls-${cls.name}-${cls.line_start}`} value={cls.name}>
                    class: {cls.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {blastQuery.isLoading ? (
            <p className="text-sm text-[#aab2b9]">Computing Blast Radius graph...</p>
          ) : blastQuery.isError ? (
            <p className="text-sm text-red-400">{extractApiError(blastQuery.error)}</p>
          ) : blastQuery.data ? (
            <BlastRadiusView
              blastRadius={blastQuery.data}
              onSelectFile={(fp) => {
                setSelectedPath(fp);
                setSelectedSymbol("");
              }}
            />
          ) : (
            <p className="text-sm text-[#6f7883]">
              Select an indexed file to compute its Blast Radius.
            </p>
          )}
        </div>
      ) : activeTab === "dependencies" ? (
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5">
          {depsQuery.isLoading ? (
            <p className="text-sm text-[#aab2b9]">Loading NetworkX dependency graph...</p>
          ) : depsQuery.data ? (
            <DependencyGraphView
              graph={depsQuery.data}
              onSelectFile={(fp) => {
                setSelectedPath(fp);
                setActiveTab("source");
              }}
            />
          ) : (
            <p className="text-sm text-[#6f7883]">
              Index this repository to compute its dependency graph.
            </p>
          )}
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 min-h-[620px]">
          {/* File Tree */}
          <div className="lg:col-span-3 rounded-xl bg-[#0f1318] border border-[#222933] flex flex-col overflow-hidden">
            <div className="p-3 border-b border-[#222933]">
              <div className="relative">
                <Search
                  size={14}
                  className="absolute left-3 top-1/2 -translate-y-1/2 text-[#6f7883]"
                />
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
                    ? "Repository not indexed yet. Click Index Files on Dashboard."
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
                      className={`w-full text-left px-3 py-2.5 flex items-center justify-between gap-2 text-xs transition-colors ${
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

          {/* Monaco Code Viewer */}
          <div className="lg:col-span-6 rounded-xl bg-[#0f1318] border border-[#222933] flex flex-col overflow-hidden">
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
                <div className="flex-1 min-h-[560px]">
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

          {/* Extracted Symbols & Imports Panel */}
          <div className="lg:col-span-3 rounded-xl bg-[#0f1318] border border-[#222933] p-4 space-y-4 overflow-y-auto max-h-[620px]">
            <div className="flex items-center gap-2 text-xs font-semibold text-white">
              <Boxes size={15} className="text-[#c7ff35]" />
              <span>Parsed Symbols & Imports</span>
            </div>

            {!symbols ? (
              <p className="text-xs text-[#6f7883]">
                Select a Python or JavaScript/TypeScript file to inspect extracted AST/Tree-sitter metadata.
              </p>
            ) : (
              <div className="space-y-4 text-xs">
                {symbols.warnings && symbols.warnings.length > 0 && (
                  <div className="p-2.5 rounded-lg bg-[#ff7a18]/10 border border-[#ff7a18]/40 text-[#ffb380] space-y-1">
                    <div className="flex items-center gap-1.5 font-semibold">
                      <AlertTriangle size={13} /> Parser Warnings
                    </div>
                    {symbols.warnings.map((w, idx) => (
                      <p key={idx}>
                        Line {w.line}: {w.message}
                      </p>
                    ))}
                  </div>
                )}

                <div>
                  <p className="text-[11px] uppercase tracking-wider text-[#6f7883] mb-1.5">
                    Classes ({symbols.classes.length})
                  </p>
                  {symbols.classes.length === 0 ? (
                    <p className="text-[#6f7883]">None</p>
                  ) : (
                    <ul className="space-y-1.5">
                      {symbols.classes.map((cls) => (
                        <li
                          key={`${cls.name}-${cls.line_start}`}
                          className="p-2 rounded bg-[#090b0d] border border-[#222933]"
                        >
                          <div className="flex justify-between">
                            <span className="font-mono-code text-white font-medium">{cls.name}</span>
                            <span className="text-[#6f7883] font-mono-code">
                              L{cls.line_start}-{cls.line_end}
                            </span>
                          </div>
                          {cls.methods.length > 0 && (
                            <p className="mt-1 text-[11px] text-[#aab2b9] font-mono-code">
                              Methods: {cls.methods.map((m) => m.name).join(", ")}
                            </p>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div>
                  <p className="text-[11px] uppercase tracking-wider text-[#6f7883] mb-1.5">
                    Functions ({symbols.functions.length})
                  </p>
                  {symbols.functions.length === 0 ? (
                    <p className="text-[#6f7883]">None</p>
                  ) : (
                    <ul className="space-y-1">
                      {symbols.functions.map((fn) => (
                        <li
                          key={`${fn.name}-${fn.line_start}`}
                          className="p-2 rounded bg-[#090b0d] border border-[#222933] flex items-center justify-between gap-2"
                        >
                          <span className="font-mono-code text-[#c7ff35] truncate">
                            {fn.name}({fn.args.join(", ")})
                          </span>
                          <span className="text-[#6f7883] font-mono-code shrink-0">
                            L{fn.line_start}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div>
                  <p className="text-[11px] uppercase tracking-wider text-[#6f7883] mb-1.5">
                    Imports ({symbols.imports.length})
                  </p>
                  {symbols.imports.length === 0 ? (
                    <p className="text-[#6f7883]">None</p>
                  ) : (
                    <ul className="space-y-1">
                      {symbols.imports.map((imp, idx) => (
                        <li
                          key={`${imp.module}-${imp.line}-${idx}`}
                          className="p-2 rounded bg-[#090b0d] border border-[#222933] flex items-center justify-between gap-2"
                        >
                          <span className="font-mono-code text-[#aab2b9] truncate">
                            {imp.module || "(relative)"}
                          </span>
                          <span className="text-[#6f7883] font-mono-code shrink-0">
                            L{imp.line}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
