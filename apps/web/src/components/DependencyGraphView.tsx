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
import { AlertTriangle, Package } from "lucide-react";
import type { DependencyGraphResponse } from "../types/api";

interface DependencyGraphViewProps {
  graph: DependencyGraphResponse;
  onSelectFile?: (filePath: string) => void;
}

export const DependencyGraphView: React.FC<DependencyGraphViewProps> = ({
  graph,
  onSelectFile,
}) => {
  const { nodes, edges } = useMemo(() => {
    const sortedNodes = [...graph.nodes].sort(
      (a, b) => b.in_degree + b.out_degree - (a.in_degree + a.out_degree)
    );
    const cols = Math.max(2, Math.ceil(Math.sqrt(sortedNodes.length)));

    const flowNodes: Node[] = sortedNodes.map((n, index) => {
      const col = index % cols;
      const row = Math.floor(index / cols);
      const isHub = n.in_degree + n.out_degree >= 2;
      return {
        id: n.id,
        position: { x: col * 260, y: row * 120 },
        data: {
          label: `${n.id} (in:${n.in_degree} out:${n.out_degree})`,
        },
        style: {
          background: "#0f1318",
          color: "#f4f6f7",
          border: isHub ? "1px solid #ff7a18" : "1px solid #323c4a",
          borderRadius: "8px",
          fontSize: "11px",
          fontFamily: "JetBrains Mono, monospace",
          padding: "8px 12px",
          width: 230,
        },
      };
    });

    const flowEdges: Edge[] = graph.edges
      .filter((e) => e.relation !== "external_package")
      .map((e) => ({
        id: e.id,
        source: e.source_file,
        target: e.target_file,
        animated: e.is_cycle,
        label: e.is_cycle ? "cycle" : undefined,
        style: {
          stroke: e.is_cycle ? "#ff7a18" : "#c7ff35",
          strokeWidth: e.is_cycle ? 2.2 : 1.5,
        },
        labelStyle: { fill: "#ff7a18", fontSize: 10 },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: e.is_cycle ? "#ff7a18" : "#c7ff35",
        },
      }));

    return { nodes: flowNodes, edges: flowEdges };
  }, [graph]);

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
