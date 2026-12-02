import React from "react";
import { Layers } from "lucide-react";

interface PlaceholderWorkspacePageProps {
  title: string;
  phase: string;
  description: string;
}

export const PlaceholderWorkspacePage: React.FC<PlaceholderWorkspacePageProps> = ({
  title,
  phase,
  description,
}) => (
  <div className="max-w-4xl mx-auto">
    <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-8">
      <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded bg-[#151b22] border border-[#222933] text-xs font-mono-code text-[#c7ff35] mb-4">
        <Layers size={14} />
        <span>SCHEDULED FOR {phase}</span>
      </div>
      <h1 className="font-display text-2xl font-bold text-white">{title}</h1>
      <p className="mt-2 text-sm text-[#aab2b9] leading-relaxed">{description}</p>
    </div>
  </div>
);
