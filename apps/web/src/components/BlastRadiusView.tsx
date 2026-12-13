import React, { useMemo } from "react";
import {
  Background,
  Controls,
  MarkerType,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import type { BlastRadiusResponse } from "../types/api";

interface BlastRadiusViewProps {
  blastRadius: BlastRadiusResponse;
  onSelectFile?: (filePath: string) => void;
}

export const BlastRadiusView: React.FC<BlastRadiusViewProps> = ({
  blastRadius,
  onSelectFile,
}) => {
  const { nodes, edges } = useMemo(() => {
    const byHop = new Map<number, typeof blastRadius.nodes>();
    for (const n of blastRadius.nodes) {
      const list = byHop.get(n.hop) ?? [];
      list.push(n);
      byHop.set(n.hop, list);
    }

    const flowNodes: Node[] = [];
    for (const [hop, hopNodes] of Array.from(byHop.entries()).sort((a, b) => a[0] - b[0])) {
      hopNodes.forEach((n, idx) => {
        const yOffset = (idx - (hopNodes.length - 1) / 2) * 90 + 220;
        const borderColor = n.is_target
          ? "#ff7a18"
          : hop === 1
            ? "#c7ff35"
            : "#475569";
        flowNodes.push({
          id: n.id,
          position: { x: 60 + hop * 290, y: Math.max(24, yOffset) },
          data: {
            label: (
              <div className="text-left">
                <div className="font-mono-code text-[11px] font-semibold text-white truncate max-w-[210px]">
                  {n.label}
                </div>
                <div className="text-[10px] text-[#aab2b9] mt-0.5">
                  {n.is_target ? "Target" : `Hop ${n.hop}`} · {n.language}
                  {n.caller_count > 0 ? ` · ${n.caller_count} call(s)` : ""}
                </div>
              </div>
            ),
          },
          style: {
            background: n.is_target ? "#1c140d" : "#11161c",
            border: `1.5px solid ${borderColor}`,
            borderRadius: "10px",
            padding: "8px 10px",
            width: 240,
          },
        });
      });
    }

    const flowEdges: Edge[] = blastRadius.edges.map((e, i) => ({
      id: `br-${i}-${e.source}-${e.target}`,
      source: e.source,
      target: e.target,
      label: e.relation,
      labelStyle: { fill: "#6f7883", fontSize: 10 },
      labelBgStyle: { fill: "#090b0d" },
      animated: e.hop === 1,
      style: {
        stroke: e.hop === 1 ? "#c7ff35" : "#475569",
        strokeWidth: e.hop === 1 ? 2 : 1.3,
      },
      markerEnd: {
        type: MarkerType.ArrowClosed,
        color: e.hop === 1 ? "#c7ff35" : "#475569",
      },
    }));

    return { nodes: flowNodes, edges: flowEdges };
  }, [blastRadius]);

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="p-3 rounded-lg bg-[#090b0d] border border-[#222933]">
          <p className="text-[11px] text-[#6f7883]">Direct Dependents</p>
          <p className="font-display text-lg font-bold text-[#c7ff35]">
            {blastRadius.metrics.direct_dependents}
          </p>
        </div>
        <div className="p-3 rounded-lg bg-[#090b0d] border border-[#222933]">
          <p className="text-[11px] text-[#6f7883]">Transitive Dependents</p>
          <p className="font-display text-lg font-bold text-white">
            {blastRadius.metrics.transitive_dependents}
          </p>
        </div>
        <div className="p-3 rounded-lg bg-[#090b0d] border border-[#222933]">
          <p className="text-[11px] text-[#6f7883]">Function Call Sites</p>
          <p className="font-display text-lg font-bold text-[#ff7a18]">
            {blastRadius.metrics.caller_count}
          </p>
        </div>
        <div className="p-3 rounded-lg bg-[#090b0d] border border-[#222933]">
          <p className="text-[11px] text-[#6f7883]">Blast Risk</p>
          <p className="font-mono-code text-sm font-bold uppercase text-white mt-1">
            {blastRadius.metrics.risk_level}
          </p>
        </div>
      </div>

      <div className="h-[420px] rounded-xl border border-[#222933] bg-[#090b0d] overflow-hidden">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          fitView
          onNodeClick={(_, node) => onSelectFile?.(node.id)}
        >
          <Background color="#1d242d" gap={18} />
          <Controls />
        </ReactFlow>
      </div>

      {blastRadius.impacted_symbols.length > 0 && (
        <div className="rounded-lg bg-[#090b0d] border border-[#222933] p-4 space-y-2">
          <h3 className="text-xs font-semibold text-white">
            Callers of <span className="font-mono-code text-[#c7ff35]">{blastRadius.symbol_name}</span>
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
            {blastRadius.impacted_symbols.map((c, idx) => (
              <button
                key={`${c.file_path}-${c.caller_symbol}-${c.line}-${idx}`}
                type="button"
                onClick={() => onSelectFile?.(c.file_path)}
                className="text-left px-3 py-2 rounded-md bg-[#11161c] border border-[#222933] hover:border-[#ff7a18]/50 text-xs flex items-center justify-between gap-2"
              >
                <span className="font-mono-code text-white truncate">
                  {c.file_path}::{c.caller_symbol}
                </span>
                <span className="text-[11px] font-mono-code text-[#ff7a18] shrink-0">
                  L{c.line}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
