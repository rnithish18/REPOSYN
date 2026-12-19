import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import {
  BookOpen,
  Bot,
  FileCode2,
  MessageSquareCode,
  Send,
  Sparkles,
  Trash2,
  User as UserIcon,
} from "lucide-react";
import {
  askRepositoryChat,
  clearRepositoryChatHistory,
  explainFunctionWithRepoMind,
  extractApiError,
  fetchRepositories,
  fetchRepositoryChatHistory,
  generateRepoMindDocs,
} from "../services/api";
import { useAuthStore } from "../store/authStore";
import type { ExplainFunctionResponse, RepoMindDocsResponse } from "../types/api";

const STARTER_PROMPTS = [
  "Explain the complete project architecture",
  "Where is authentication implemented?",
  "Which function handles database connections?",
  "Identify possible error-handling problems",
];

export const ChatPage: React.FC = () => {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { selectedRepoId, setSelectedRepoId } = useAuthStore();
  const [question, setQuestion] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [docsResult, setDocsResult] = useState<RepoMindDocsResponse | null>(null);
  const [fnFilePath, setFnFilePath] = useState("");
  const [fnName, setFnName] = useState("");
  const [explainResult, setExplainResult] = useState<ExplainFunctionResponse | null>(null);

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

  const activeRepo = repos.find((r) => r.id === selectedRepoId) ?? repos[0] ?? null;

  const historyQuery = useQuery({
    queryKey: ["repo-chat", activeRepo?.id],
    queryFn: () => fetchRepositoryChatHistory(activeRepo!.id),
    enabled: Boolean(activeRepo?.id),
  });

  const askMutation = useMutation({
    mutationFn: ({ repoId, q }: { repoId: string; q: string }) =>
      askRepositoryChat(repoId, q),
    onSuccess: () => {
      setQuestion("");
      setErrorMsg(null);
      queryClient.invalidateQueries({ queryKey: ["repo-chat", activeRepo?.id] });
    },
    onError: (err) => setErrorMsg(extractApiError(err)),
  });

  const clearMutation = useMutation({
    mutationFn: clearRepositoryChatHistory,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["repo-chat", activeRepo?.id] });
    },
  });

  const docsMutation = useMutation({
    mutationFn: () => generateRepoMindDocs(activeRepo!.id),
    onSuccess: (res) => {
      setDocsResult(res);
      setErrorMsg(null);
    },
    onError: (err) => setErrorMsg(extractApiError(err)),
  });

  const explainMutation = useMutation({
    mutationFn: () => explainFunctionWithRepoMind(activeRepo!.id, fnFilePath.trim(), fnName.trim()),
    onSuccess: (res) => {
      setExplainResult(res);
      setErrorMsg(null);
    },
    onError: (err) => setErrorMsg(extractApiError(err)),
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeRepo || !question.trim()) return;
    askMutation.mutate({ repoId: activeRepo.id, q: question.trim() });
  };

  if (repos.length === 0) {
    return (
      <div className="max-w-3xl mx-auto rounded-xl bg-[#0f1318] border border-[#222933] p-8 text-center">
        <MessageSquareCode size={28} className="mx-auto text-[#ff7a18] mb-3" />
        <h1 className="font-display text-lg font-bold text-white">No Repository Connected</h1>
        <p className="mt-2 text-sm text-[#aab2b9]">
          Connect and index a GitHub repository first to query its codebase with RAG citations.
        </p>
      </div>
    );
  }

  const messages = historyQuery.data?.items ?? [];

  return (
    <div className="max-w-5xl mx-auto flex flex-col gap-4 h-[calc(100vh-8rem)]">
      {/* Header */}
      <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <MessageSquareCode size={19} className="text-[#c7ff35]" />
          <div>
            <h1 className="font-display text-base font-bold text-white">
              Repository-Grounded Chatbot
            </h1>
            <p className="text-xs text-[#6f7883]">
              Answers cite indexed ChromaDB chunks and AST/dependency structure.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <select
            value={activeRepo?.id ?? ""}
            onChange={(e) => setSelectedRepoId(e.target.value)}
            className="px-3 py-1.5 rounded-lg bg-[#090b0d] border border-[#222933] text-sm text-white focus:outline-none focus:border-[#ff7a18]"
          >
            {repos.map((r) => (
              <option key={r.id} value={r.id}>
                {r.owner}/{r.name} ({r.branch})
              </option>
            ))}
          </select>
          {messages.length > 0 && activeRepo && (
            <button
              type="button"
              onClick={() => clearMutation.mutate(activeRepo.id)}
              className="px-3 py-1.5 rounded-lg border border-[#222933] text-xs text-[#aab2b9] hover:text-white inline-flex items-center gap-1.5"
            >
              <Trash2 size={13} />
              <span>Clear</span>
            </button>
          )}
        </div>
      </div>

      {/* Messages Container */}
      <div className="flex-1 rounded-xl bg-[#0f1318] border border-[#222933] p-5 overflow-y-auto space-y-5">
        {messages.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center max-w-xl mx-auto">
            <Bot size={28} className="text-[#ff7a18] mb-3" />
            <h2 className="font-display text-lg font-semibold text-white">
              Ask about {activeRepo?.owner}/{activeRepo?.name}
            </h2>
            <p className="mt-1.5 text-xs text-[#aab2b9]">
              Try one of these repository-grounded queries:
            </p>
            <div className="mt-5 grid grid-cols-1 sm:grid-cols-2 gap-2.5 w-full">
              {STARTER_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => setQuestion(prompt)}
                  className="text-left p-3 rounded-lg bg-[#090b0d] border border-[#222933] hover:border-[#ff7a18]/50 text-xs text-[#aab2b9] hover:text-white transition-colors"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => (
            <div
              key={msg.id}
              className={`flex gap-3 ${msg.role === "user" ? "justify-end" : "justify-start"}`}
            >
              {msg.role !== "user" && (
                <div className="p-2 h-8 w-8 rounded-lg bg-[#161c24] border border-[#222933] text-[#c7ff35] shrink-0">
                  <Bot size={16} />
                </div>
              )}

              <div
                className={`max-w-3xl rounded-xl p-4 text-sm ${
                  msg.role === "user"
                    ? "bg-[#ff7a18]/15 border border-[#ff7a18]/40 text-white"
                    : "bg-[#090b0d] border border-[#222933] text-[#f4f6f7]"
                }`}
              >
                <div className="whitespace-pre-wrap leading-relaxed text-[13px]">
                  {msg.message}
                </div>

                {msg.role !== "user" && (
                  <div className="mt-3 pt-2.5 border-t border-[#1d242e] flex flex-wrap items-center justify-between gap-2">
                    <span className="text-[11px] font-mono-code text-[#6f7883]">
                      mode: {msg.provider_used}
                    </span>
                    {msg.citations.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {msg.citations.map((cit, idx) => (
                          <button
                            key={`${cit.file_path}-${cit.line_start}-${idx}`}
                            type="button"
                            onClick={() => {
                              if (activeRepo) setSelectedRepoId(activeRepo.id);
                              navigate("/explorer");
                            }}
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[#141a21] border border-[#222933] hover:border-[#c7ff35]/60 text-[11px] font-mono-code text-[#c7ff35]"
                            title={cit.snippet}
                          >
                            <FileCode2 size={11} />
                            <span>
                              {cit.file_path}:{cit.line_start}-{cit.line_end}
                            </span>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>

              {msg.role === "user" && (
                <div className="p-2 h-8 w-8 rounded-lg bg-[#ff7a18]/20 border border-[#ff7a18]/40 text-[#ff7a18] shrink-0">
                  <UserIcon size={16} />
                </div>
              )}
            </div>
          ))
        )}
      </div>

      {errorMsg && (
        <div className="p-3 rounded-lg bg-[#ff7a18]/10 border border-[#ff7a18]/40 text-xs text-[#ffb380]">
          {errorMsg}
        </div>
      )}

      {/* Question Input */}
      <form onSubmit={handleSubmit} className="flex gap-3">
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about repository architecture, modules, auth, DB connections, or error handling..."
          className="flex-1 px-4 py-3 rounded-xl bg-[#0f1318] border border-[#222933] text-sm text-white placeholder-[#6f7883] focus:outline-none focus:border-[#ff7a18]"
        />
        <button
          type="submit"
          disabled={askMutation.isPending || !question.trim()}
          className="px-5 py-3 rounded-xl bg-[#ff7a18] hover:bg-[#ff8c38] disabled:opacity-50 text-[#090b0d] font-semibold text-sm inline-flex items-center gap-2 transition-colors"
        >
          <Send size={16} />
          <span>{askMutation.isPending ? "Retrieving..." : "Ask"}</span>
        </button>
      </form>

      {/* RepoMind: Grounded Docs Generator & Explain Function */}
      {activeRepo && (
        <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <BookOpen size={17} className="text-[#c7ff35]" />
              <div>
                <h2 className="font-display text-sm font-semibold text-white">
                  RepoMind Studio — Grounded Docs & Explain Function
                </h2>
                <p className="text-xs text-[#aab2b9]">
                  Generates Markdown docs or explains any indexed function with exact file and line citations.
                </p>
              </div>
            </div>
            <button
              type="button"
              disabled={docsMutation.isPending}
              onClick={() => docsMutation.mutate()}
              className="px-3.5 py-2 rounded-lg bg-[#141a21] border border-[#222933] hover:border-[#c7ff35]/60 text-xs font-semibold text-[#c7ff35] inline-flex items-center gap-1.5"
            >
              <Sparkles size={13} />
              <span>{docsMutation.isPending ? "Generating Docs..." : "Generate Grounded Docs"}</span>
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <input
              type="text"
              value={fnFilePath}
              onChange={(e) => setFnFilePath(e.target.value)}
              placeholder="File path (e.g. backend/app/main.py)"
              className="flex-1 min-w-[200px] px-3 py-2 rounded-lg bg-[#090b0d] border border-[#222933] text-white placeholder-[#6f7883]"
            />
            <input
              type="text"
              value={fnName}
              onChange={(e) => setFnName(e.target.value)}
              placeholder="Function name (e.g. create_app)"
              className="w-56 px-3 py-2 rounded-lg bg-[#090b0d] border border-[#222933] text-white placeholder-[#6f7883]"
            />
            <button
              type="button"
              disabled={!fnFilePath.trim() || !fnName.trim() || explainMutation.isPending}
              onClick={() => explainMutation.mutate()}
              className="px-3.5 py-2 rounded-lg bg-[#ff7a18] hover:bg-[#ff8c38] disabled:opacity-50 text-[#090b0d] font-semibold"
            >
              {explainMutation.isPending ? "Explaining..." : "Explain Function"}
            </button>
          </div>

          {explainResult && (
            <div className="p-3.5 rounded-lg bg-[#090b0d] border border-[#222933] space-y-1.5 text-xs">
              <div className="font-mono-code text-[#c7ff35]">
                {explainResult.file_path}:{explainResult.line_start}-{explainResult.line_end} ({explainResult.function_name})
              </div>
              <p className="text-[#f4f6f7] whitespace-pre-wrap">{explainResult.explanation}</p>
            </div>
          )}

          {docsResult && (
            <div className="p-3.5 rounded-lg bg-[#090b0d] border border-[#222933] space-y-2 text-xs">
              <div className="flex items-center justify-between text-[11px] font-mono-code text-[#6f7883]">
                <span>{docsResult.citations.length} cited file(s)</span>
                <span>{docsResult.provider_used}/{docsResult.model_used}</span>
              </div>
              <pre className="whitespace-pre-wrap font-mono-code text-[11px] text-[#f4f6f7] max-h-64 overflow-y-auto">
                {docsResult.markdown}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
