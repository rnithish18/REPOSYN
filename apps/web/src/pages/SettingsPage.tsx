import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, KeyRound, ServerCog, Shield } from "lucide-react";
import {
  extractApiError,
  fetchProviderSettings,
  updateProviderSettings,
} from "../services/api";

export const SettingsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const settingsQuery = useQuery({
    queryKey: ["provider-settings"],
    queryFn: fetchProviderSettings,
  });

  const [preferredProvider, setPreferredProvider] = useState("auto");
  const [preferredModel, setPreferredModel] = useState("");
  const [githubToken, setGithubToken] = useState("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    if (settingsQuery.data) {
      setPreferredProvider(settingsQuery.data.preferred_provider);
      setPreferredModel(settingsQuery.data.preferred_model ?? "");
    }
  }, [settingsQuery.data]);

  const mutation = useMutation({
    mutationFn: updateProviderSettings,
    onSuccess: (data) => {
      queryClient.setQueryData(["provider-settings"], data);
      setGithubToken("");
      setErrorMessage(null);
      setStatusMessage("Settings saved. Sensitive tokens are encrypted at rest and never logged.");
    },
    onError: (err) => {
      setStatusMessage(null);
      setErrorMessage(extractApiError(err));
    },
  });

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    mutation.mutate({
      preferred_provider: preferredProvider,
      preferred_model: preferredModel.trim() || null,
      github_token: githubToken.trim() || undefined,
    });
  };

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-white">Provider & Account Settings</h1>
        <p className="mt-1 text-sm text-[#aab2b9]">
          Configure hosted Groq or local Ollama inference and manage least-privilege GitHub access.
        </p>
      </div>

      {statusMessage && (
        <div className="p-3.5 rounded-lg bg-[#c7ff35]/10 border border-[#c7ff35]/40 text-xs text-[#c7ff35] flex items-center gap-2">
          <CheckCircle2 size={16} />
          <span>{statusMessage}</span>
        </div>
      )}

      {errorMessage && (
        <div className="p-3.5 rounded-lg bg-[#ff7a18]/10 border border-[#ff7a18]/40 text-xs text-[#ffb380]">
          {errorMessage}
        </div>
      )}

      <form
        onSubmit={handleSave}
        className="rounded-xl bg-[#0f1318] border border-[#222933] p-6 space-y-5"
      >
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <ServerCog size={17} className="text-[#ff7a18]" />
          <span>Inference Provider</span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs text-[#aab2b9] mb-1.5">Preferred Provider</label>
            <select
              value={preferredProvider}
              onChange={(e) => setPreferredProvider(e.target.value)}
              className="w-full px-3 py-2.5 rounded-lg bg-[#090b0d] border border-[#222933] text-sm text-white focus:outline-none focus:border-[#ff7a18]"
            >
              <option value="auto">Auto (Groq if configured, else Ollama / Deterministic)</option>
              <option value="groq">Groq Hosted API</option>
              <option value="ollama">Ollama Local Inference</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-[#aab2b9] mb-1.5">Model Override (optional)</label>
            <input
              type="text"
              value={preferredModel}
              onChange={(e) => setPreferredModel(e.target.value)}
              placeholder={
                settingsQuery.data?.default_groq_model ?? "llama-3.3-70b-versatile"
              }
              className="w-full px-3 py-2.5 rounded-lg bg-[#090b0d] border border-[#222933] text-sm text-white placeholder-[#6f7883] focus:outline-none focus:border-[#ff7a18]"
            />
          </div>
        </div>

        <div className="pt-4 border-t border-[#222933] space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <KeyRound size={17} className="text-[#c7ff35]" />
              <span>GitHub Access Token (Optional for Private Repos / Higher Rate Limits)</span>
            </div>
            {settingsQuery.data?.has_github_token && (
              <span className="px-2 py-0.5 rounded bg-[#c7ff35]/15 text-[#c7ff35] text-[11px] font-mono-code">
                TOKEN STORED (ENCRYPTED)
              </span>
            )}
          </div>
          <input
            type="password"
            value={githubToken}
            onChange={(e) => setGithubToken(e.target.value)}
            placeholder="Paste a fine-grained read-only GitHub PAT to update"
            className="w-full px-3 py-2.5 rounded-lg bg-[#090b0d] border border-[#222933] text-sm text-white placeholder-[#6f7883] focus:outline-none focus:border-[#ff7a18]"
          />
          <p className="text-xs text-[#6f7883] flex items-center gap-1.5">
            <Shield size={13} />
            <span>
              Tokens are encrypted with server-side Fernet encryption and never sent back to the browser.
            </span>
          </p>
        </div>

        <div className="flex items-center justify-between pt-2">
          {settingsQuery.data?.has_github_token ? (
            <button
              type="button"
              onClick={() =>
                mutation.mutate({
                  preferred_provider: preferredProvider,
                  preferred_model: preferredModel.trim() || null,
                  clear_github_token: true,
                })
              }
              className="px-3.5 py-2 rounded-lg border border-[#323c4a] text-xs text-[#aab2b9] hover:text-white"
            >
              Revoke Stored GitHub Token
            </button>
          ) : (
            <div />
          )}

          <button
            type="submit"
            disabled={mutation.isPending}
            className="px-5 py-2.5 rounded-lg bg-[#ff7a18] hover:bg-[#ff8c38] text-[#090b0d] text-xs font-semibold transition-colors"
          >
            {mutation.isPending ? "Saving..." : "Save Settings"}
          </button>
        </div>
      </form>
    </div>
  );
};
