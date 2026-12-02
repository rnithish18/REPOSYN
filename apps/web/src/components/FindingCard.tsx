import React from "react";
import {
  AlertOctagon,
  AlertTriangle,
  FileCode2,
  Info,
  ShieldAlert,
} from "lucide-react";
import type { FindingItem } from "../types/api";

interface FindingCardProps {
  finding: FindingItem;
  onStatusChange?: (findingId: string, status: string) => void;
  onOpenExplorer?: (repoId: string) => void;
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
}) => {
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
    </article>
  );
};
