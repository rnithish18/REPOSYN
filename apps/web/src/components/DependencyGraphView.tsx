import React, { useMemo, useState } from "react";
import {
  Background,
  Controls,
  MarkerType,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { AlertTriangle, Package, Search } from "lucide-react";
import type { DependencyGraphResponse } from "../types/api";

interface DependencyGraphViewProps {
  graph: DependencyGraphResponse;
  onSelectFile?: (filePath: string) => void;
}

export const DependencyGraphView: React.FC<DependencyGraphViewProps> = ({
  graph,
  onSelectFile,
}) => {
  const [nodeSearch, setNodeSearch] = useState("");
  const [cyclesOnly, setCyclesOnly] = useState(false);
  const [highRiskOnly, setHighRiskOnly] = useState(false);

  const cycleNodeSet = useMemo(() => {
    const s = new Set<string>();
    for (const c of graph.cycles) {
      for (const n of c) s.add(n);
    }
    return s;
  }, [graph.cycles]);

  const { nodes, edges } = useMemo(() => {
    const q = nodeSearch.trim().toLowerCase();
    const sortedNodes = [...graph.nodes]
      .filter((n) => {
        const isCycle = cycleNodeSet.has(n.id);
        const isHighRisk = isCycle || n.in_degree >= 3 || n.in_degree + n.out_degree >= 4;
        if (q && !n.id.toLowerCase().includes(q)) return false;
        if (cyclesOnly && !isCycle) return false;
        if (highRiskOnly && !isHighRisk) return false;
        return true;
      })
      .sort((a, b) => b.in_degree + b.out_degree - (a.in_degree + a.out_degree));
    const cols = Math.max(2, Math.ceil(Math.sqrt(sortedNodes.length)));
    const visibleIds = new Set(sortedNodes.map((n) => n.id));

    const flowNodes: Node[] = sortedNodes.map((n, index) => {
      const col = index % cols;
      const row = Math.floor(index / cols);
      const isCycle = cycleNodeSet.has(n.id);
      const isHighRisk = isCycle || n.in_degree >= 3 || n.in_degree + n.out_degree >= 4;
      const tag = isCycle ? " [CYCLE]" : isHighRisk ? " [HIGH RISK]" : "";
      return {
        id: n.id,
        position: { x: col * 260, y: row * 120 },
        data: {
          label: `${n.id}${tag} (in:${n.in_degree} out:${n.out_degree})`,
        },
        style: {
          background: isCycle ? "#1d1113" : "#0f1318",
          color: "#f4f6f7",
          border: isCycle
            ? "1.5px solid #ef4444"
            : isHighRisk
            ? "1.5px solid #ff7a18"
            : "1px solid #323c4a",
          borderRadius: "8px",
          fontSize: "11px",
          fontFamily: "JetBrains Mono, monospace",
          padding: "8px 12px",
          width: 235,
          cursor: "pointer",
        },
      };
    });

    const flowEdges: Edge[] = graph.edges
      .filter(
        (e) =>
          e.relation !== "external_package" &&
          visibleIds.has(e.source_file) &&
          visibleIds.has(e.target_file)
      )
      .map((e) => ({
        id: e.id,
        source: e.source_file,
        target: e.target_file,
        animated: e.is_cycle,
        label: e.is_cycle ? "cycle" : undefined,
        style: {
          stroke: e.is_cycle ? "#ef4444" : "#c7ff35",
          strokeWidth: e.is_cycle ? 2.4 : 1.5,
        },
        labelStyle: { fill: "#ef4444", fontSize: 10 },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: e.is_cycle ? "#ef4444" : "#c7ff35",
        },
      }));

    return { nodes: flowNodes, edges: flowEdges };
  }, [graph, nodeSearch, cyclesOnly, highRiskOnly, cycleNodeSet]);

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="p-3 rounded-lg bg-[#090b0d] border border-[#222933]">
          <p className="text-[11px] text-[#6f7883]">Internal Files</p>
          <p className="mt-1 font-display text-xl font-bold text-white">
            {graph.metrics.internal_file_count}
          </p>
        </div>
        <div className="p-3 rounded-lg bg-[#090b0d] border border-[#222933]">
          <p className="text-[11px] text-[#6f7883]">Internal Edges</p>
          <p className="mt-1 font-display text-xl font-bold text-[#c7ff35]">
            {graph.metrics.internal_edge_count}
          </p>
        </div>
        <div className="p-3 rounded-lg bg-[#090b0d] border border-[#222933]">
          <p className="text-[11px] text-[#6f7883]">External Packages</p>
          <p className="mt-1 font-display text-xl font-bold text-white">
            {graph.metrics.external_package_count}
          </p>
        </div>
        <div className="p-3 rounded-lg bg-[#090b0d] border border-[#222933]">
          <p className="text-[11px] text-[#6f7883]">Detected Cycles</p>
          <p
            className={`mt-1 font-display text-xl font-bold ${
              graph.metrics.cycle_count > 0 ? "text-[#ff7a18]" : "text-[#c7ff35]"
            }`}
          >
            {graph.metrics.cycle_count}
          </p>
        </div>
      </div>

      {graph.cycles.length > 0 && (
        <div className="p-3.5 rounded-lg bg-[#ff7a18]/10 border border-[#ff7a18]/40 text-xs text-[#ffb380] flex items-start gap-2.5">
          <AlertTriangle size={16} className="shrink-0 mt-0.5 text-[#ff7a18]" />
          <div>
            <span className="font-semibold text-white">Circular import cycles detected:</span>{" "}
            {graph.cycles.map((c) => c.join(" -> ")).join(" | ")}
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <div className="relative flex-1 min-w-[200px]">
          <Search size={13} className="absolute left-3 top-1/2 -translate-y-1/2 text-[#6f7883]" />
          <input
            type="text"
            value={nodeSearch}
            onChange={(e) => setNodeSearch(e.target.value)}
            placeholder="Search graph nodes by file path..."
            className="w-full pl-8 pr-3 py-1.5 rounded-lg bg-[#090b0d] border border-[#222933] text-xs text-white placeholder-[#6f7883]"
          />
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <button
            type="button"
            onClick={() => setCyclesOnly((v) => !v)}
            className={`px-3 py-1.5 rounded-lg border font-mono-code ${
              cyclesOnly
                ? "bg-red-500/15 border-red-500/50 text-red-300"
                : "bg-[#090b0d] border-[#222933] text-[#aab2b9]"
            }`}
          >
            Cycles Only
          </button>
          <button
            type="button"
            onClick={() => setHighRiskOnly((v) => !v)}
            className={`px-3 py-1.5 rounded-lg border font-mono-code ${
              highRiskOnly
                ? "bg-[#ff7a18]/15 border-[#ff7a18]/50 text-[#ff7a18]"
                : "bg-[#090b0d] border-[#222933] text-[#aab2b9]"
            }`}
          >
            High-Risk Nodes
          </button>
          <span className="text-[11px] text-[#6f7883]">Click node to open code</span>
        </div>
      </div>

      <div className="h-[440px] rounded-lg border border-[#222933] bg-[#090b0d] overflow-hidden">
        {nodes.length === 0 ? (
          <div className="h-full flex items-center justify-center text-xs text-[#6f7883]">
            No internal module dependency nodes found yet.
          </div>
        ) : (
          <ReactFlow
            nodes={nodes}
            edges={edges}
            fitView
            onNodeClick={(_event, node) => onSelectFile?.(node.id)}
          >
            <Background color="#1d242e" gap={18} />
            <Controls />
          </ReactFlow>
        )}
      </div>

      {graph.external_packages.length > 0 && (
        <div className="p-4 rounded-lg bg-[#090b0d] border border-[#222933]">
          <div className="flex items-center gap-2 text-xs font-semibold text-white mb-2.5">
            <Package size={14} className="text-[#c7ff35]" />
            <span>External Packages Imported</span>
          </div>
          <div className="flex flex-wrap gap-2">
            {graph.external_packages.map((pkg) => (
              <span
                key={pkg.name}
                className="px-2.5 py-1 rounded bg-[#141920] border border-[#222933] text-xs font-mono-code text-[#aab2b9]"
              >
                {pkg.name} ({pkg.import_count})
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
