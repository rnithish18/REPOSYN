import React, { useState } from "react";
import {
  AlertOctagon,
  AlertTriangle,
  CheckCircle2,
  Copy,
  Download,
  FileCode2,
  FlaskConical,
  Info,
  ShieldAlert,
  ShieldCheck,
  Wrench,
} from "lucide-react";
import type {
  EvidenceTrailItem,
  FindingItem,
  FixPreviewResponse,
  ProofModeResponse,
} from "../types/api";

interface FindingCardProps {
  finding: FindingItem;
  onStatusChange?: (findingId: string, status: string) => void;
  onOpenExplorer?: (repoId: string) => void;
  evidenceTrail?: EvidenceTrailItem;
  onProve?: (findingId: string) => void;
  proveResult?: ProofModeResponse;
  isProving?: boolean;
  onFixPreview?: (findingId: string) => void;
  fixPreviewResult?: FixPreviewResponse;
  isGeneratingFix?: boolean;
}

const STATUS_OPTIONS = [
  "needs_review",
  "confirmed",
  "false_positive",
  "resolved",
  "accepted_risk",
];

export function SeverityBadge({ severity }: { severity: string }) {
  const sev = severity.toLowerCase();
  if (sev === "critical") {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded border bg-red-500/15 border-red-500/40 text-red-400 text-[11px] font-mono-code uppercase">
        <AlertOctagon size={12} /> CRITICAL
      </span>
    );
  }
  if (sev === "high") {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded border bg-[#ff7a18]/15 border-[#ff7a18]/40 text-[#ff7a18] text-[11px] font-mono-code uppercase">
        <ShieldAlert size={12} /> HIGH
      </span>
    );
  }
  if (sev === "medium") {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded border bg-amber-500/15 border-amber-500/40 text-amber-300 text-[11px] font-mono-code uppercase">
        <AlertTriangle size={12} /> MEDIUM
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded border bg-[#151b22] border-[#323c4a] text-[#aab2b9] text-[11px] font-mono-code uppercase">
      <Info size={12} /> {sev.toUpperCase()}
    </span>
  );
}

export const FindingCard: React.FC<FindingCardProps> = ({
  finding,
  onStatusChange,
  onOpenExplorer,
  evidenceTrail,
  onProve,
  proveResult,
  isProving,
  onFixPreview,
  fixPreviewResult,
  isGeneratingFix,
}) => {
  const [showExcerpt, setShowExcerpt] = useState(false);
  const [copiedPatch, setCopiedPatch] = useState(false);
  const [fixViewTab, setFixViewTab] = useState<"diff" | "before_after">("diff");
  const loc = finding.line_start
    ? finding.line_end && finding.line_end !== finding.line_start
      ? `${finding.file_path}:${finding.line_start}-${finding.line_end}`
      : `${finding.file_path}:${finding.line_start}`
    : `${finding.file_path}:unknown`;

  return (
    <article className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <SeverityBadge severity={finding.severity} />
            <span className="px-2 py-0.5 rounded bg-[#141a21] border border-[#222933] text-[11px] font-mono-code text-[#c7ff35]">
              {finding.scanner_source}
              {finding.rule_id ? ` · ${finding.rule_id}` : ""}
            </span>
            <span className="text-[11px] font-mono-code text-[#6f7883]">
              {finding.category} · conf {Math.round(finding.confidence * 100)}%
            </span>
          </div>
          <h3 className="text-sm font-semibold text-white">{finding.title}</h3>
        </div>

        <div className="flex items-center gap-2">
          {onOpenExplorer && (
            <button
              type="button"
              onClick={() => onOpenExplorer(finding.repo_id)}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-[#141a21] border border-[#222933] hover:border-[#c7ff35]/50 text-[11px] font-mono-code text-[#aab2b9] hover:text-[#c7ff35]"
            >
              <FileCode2 size={12} />
              <span>{loc}</span>
            </button>
          )}
          {onStatusChange && (
            <select
              aria-label="Verification status"
              value={finding.status}
              onChange={(e) => onStatusChange(finding.id, e.target.value)}
              className="px-2.5 py-1 rounded-md bg-[#090b0d] border border-[#222933] text-[11px] font-mono-code text-white focus:outline-none focus:border-[#ff7a18]"
            >
              {STATUS_OPTIONS.map((opt) => (
                <option key={opt} value={opt}>
                  {opt}
                </option>
              ))}
            </select>
          )}
        </div>
      </div>

      <p className="text-xs text-[#aab2b9] leading-relaxed">{finding.description}</p>

      {finding.evidence && (
        <pre className="p-3 rounded-lg bg-[#090b0d] border border-[#222933] text-xs font-mono-code text-[#f4f6f7] overflow-x-auto">
          {finding.evidence}
        </pre>
      )}

      {finding.reproduction_scenario && (
        <div className="text-xs text-[#aab2b9]">
          <span className="font-semibold text-white">Reproduction idea: </span>
          {finding.reproduction_scenario}
        </div>
      )}

      {finding.recommendation && (
        <div className="p-3 rounded-lg bg-[#12171e] border border-[#222933] text-xs text-[#c7ff35]">
          <span className="font-semibold">Suggested action: </span>
          <span className="text-[#f4f6f7]">{finding.recommendation}</span>
        </div>
      )}

      {(evidenceTrail || onProve || (onFixPreview && finding.type === "bug")) && (
        <div className="pt-2 border-t border-[#1b222c] flex flex-wrap items-center justify-between gap-2 text-[11px]">
          {evidenceTrail ? (
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded border font-mono-code ${
                  evidenceTrail.evidence_status === "verified"
                    ? "bg-[#c7ff35]/10 border-[#c7ff35]/40 text-[#c7ff35]"
                    : "bg-amber-500/10 border-amber-500/40 text-amber-300"
                }`}
              >
                <CheckCircle2 size={11} />
                <span>evidence: {evidenceTrail.evidence_status}</span>
              </span>
              <span className="font-mono-code text-[#6f7883]">
                commit {evidenceTrail.commit_sha.slice(0, 12)}
              </span>
              {evidenceTrail.source_excerpt && (
                <button
                  type="button"
                  onClick={() => setShowExcerpt((v) => !v)}
                  className="text-[#ff7a18] hover:underline font-mono-code"
                >
                  {showExcerpt ? "Hide verified source" : "View verified source"}
                </button>
              )}
            </div>
          ) : (
            <span />
          )}

          <div className="flex flex-wrap items-center gap-2">
            {onProve && (
              <button
                type="button"
                disabled={isProving}
                onClick={() => onProve(finding.id)}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-[#141a21] border border-[#222933] hover:border-[#ff7a18]/50 text-[#f4f6f7] hover:text-[#ff7a18] disabled:opacity-50 font-mono-code"
              >
                <FlaskConical size={12} />
                <span>{isProving ? "Running Sandbox..." : "Prove in Sandbox"}</span>
              </button>
            )}
            {onFixPreview && finding.type === "bug" && (
              <button
                type="button"
                disabled={isGeneratingFix}
                onClick={() => onFixPreview(finding.id)}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-[#141a21] border border-[#222933] hover:border-[#c7ff35]/50 text-[#f4f6f7] hover:text-[#c7ff35] disabled:opacity-50 font-mono-code"
              >
                <Wrench size={12} />
                <span>{isGeneratingFix ? "Verifying Patch..." : "Generate Fix Preview"}</span>
              </button>
            )}
          </div>
        </div>
      )}

      {showExcerpt && evidenceTrail?.source_excerpt && (
        <pre className="p-3 rounded-lg bg-[#090b0d] border border-[#c7ff35]/30 text-[11px] font-mono-code text-[#f4f6f7] overflow-x-auto">
          {evidenceTrail.source_excerpt}
        </pre>
      )}

      {proveResult && (
        <div className="p-3 rounded-lg bg-[#090b0d] border border-[#222933] space-y-2 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 font-mono-code text-[#c7ff35]">
              <ShieldCheck size={13} />
              <span>
                Proof Mode: {proveResult.status}
                {proveResult.container_isolated ? " (isolated container)" : " (host execution blocked)"}
              </span>
            </span>
            <span className="font-mono-code text-[10px] text-[#6f7883]">
              {proveResult.syntax_status}
            </span>
          </div>
          <p className="text-[11px] text-[#aab2b9]">{proveResult.output}</p>
          <pre className="p-2.5 rounded bg-[#0c0f13] border border-[#1d242d] text-[11px] font-mono-code text-[#f4f6f7] overflow-x-auto">
            {proveResult.test_code}
          </pre>
        </div>
      )}

      {fixPreviewResult && (
        <div className="p-3 rounded-lg bg-[#090b0d] border border-[#222933] space-y-2 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded border font-mono-code text-[11px] ${
                  fixPreviewResult.verification_status === "Verified"
                    ? "bg-[#c7ff35]/10 border-[#c7ff35]/40 text-[#c7ff35]"
                    : "bg-amber-500/10 border-amber-500/40 text-amber-300"
                }`}
              >
                <ShieldCheck size={12} />
                <span>
                  Fix Preview: {fixPreviewResult.verification_label || fixPreviewResult.verification_status}
                </span>
              </span>
              <span className="font-mono-code text-[10px] text-[#6f7883]">
                {fixPreviewResult.provider_used}/{fixPreviewResult.model_used}
                {fixPreviewResult.container_isolated ? " · Docker sandbox" : ""}
              </span>
            </div>
            {fixPreviewResult.patch_diff && (
              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => {
                    navigator.clipboard?.writeText(fixPreviewResult.patch_diff);
                    setCopiedPatch(true);
                    setTimeout(() => setCopiedPatch(false), 1800);
                  }}
                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[#141a21] border border-[#222933] hover:border-[#ff7a18]/50 text-[#f4f6f7] hover:text-[#ff7a18] font-mono-code text-[11px]"
                >
                  <Copy size={11} />
                  <span>{copiedPatch ? "Copied" : "Copy patch"}</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const blob = new Blob([fixPreviewResult.patch_diff], {
                      type: "text/x-patch;charset=utf-8",
                    });
                    const url = URL.createObjectURL(blob);
                    const a = document.createElement("a");
                    a.href = url;
                    a.download = `${fixPreviewResult.patched_file_path.replace(/[^\w.-]+/g, "_")}.patch`;
                    a.click();
                    URL.revokeObjectURL(url);
                  }}
                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[#141a21] border border-[#222933] hover:border-[#c7ff35]/50 text-[#f4f6f7] hover:text-[#c7ff35] font-mono-code text-[11px]"
                >
                  <Download size={11} />
                  <span>Download .patch</span>
                </button>
              </div>
            )}
          </div>
          {fixPreviewResult.error && (
            <p className="text-[11px] text-amber-300">{fixPreviewResult.error}</p>
          )}
          {fixPreviewResult.test_output && (
            <p className="text-[11px] text-[#aab2b9]">{fixPreviewResult.test_output}</p>
          )}
          {(fixPreviewResult.before_code || fixPreviewResult.after_code) && (
            <div className="flex items-center gap-2 text-[11px] font-mono-code">
              <button
                type="button"
                onClick={() => setFixViewTab("diff")}
                className={`px-2 py-0.5 rounded border ${
                  fixViewTab === "diff"
                    ? "bg-[#141a21] border-[#ff7a18]/60 text-[#ff7a18]"
                    : "bg-[#0c0f13] border-[#222933] text-[#6f7883]"
                }`}
              >
                Unified Diff
              </button>
              <button
                type="button"
                onClick={() => setFixViewTab("before_after")}
                className={`px-2 py-0.5 rounded border ${
                  fixViewTab === "before_after"
                    ? "bg-[#141a21] border-[#c7ff35]/60 text-[#c7ff35]"
                    : "bg-[#0c0f13] border-[#222933] text-[#6f7883]"
                }`}
              >
                Before / After Code
              </button>
            </div>
          )}
          {fixViewTab === "diff" && fixPreviewResult.patch_diff && (
            <pre className="p-2.5 rounded bg-[#0c0f13] border border-[#1d242d] text-[11px] font-mono-code text-[#f4f6f7] overflow-x-auto">
              {fixPreviewResult.patch_diff}
            </pre>
          )}
          {fixViewTab === "before_after" && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
              <div>
                <div className="text-[10px] font-mono-code text-[#ff7a18] mb-1">Before</div>
                <pre className="p-2.5 rounded bg-[#0c0f13] border border-[#1d242d] text-[11px] font-mono-code text-[#aab2b9] overflow-x-auto max-h-64">
                  {fixPreviewResult.before_code}
                </pre>
              </div>
              <div>
                <div className="text-[10px] font-mono-code text-[#c7ff35] mb-1">After (Temp Copy)</div>
                <pre className="p-2.5 rounded bg-[#0c0f13] border border-[#1d242d] text-[11px] font-mono-code text-[#f4f6f7] overflow-x-auto max-h-64">
                  {fixPreviewResult.after_code}
                </pre>
              </div>
            </div>
          )}
          <p className="text-[10px] text-[#6f7883]">
            Read-only preview. REPOSYN never applies or commits patches automatically.
          </p>
        </div>
      )}
    </article>
  );
};
