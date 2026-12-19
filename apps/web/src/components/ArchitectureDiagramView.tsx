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
import { Download } from "lucide-react";
import type { ArchitectureDiagramResponse } from "../types/api";

interface Props {
  diagram: ArchitectureDiagramResponse;
}

const LAYER_COLORS: Record<string, string> = {
  frontend: "#ff7a18",
  backend: "#c7ff35",
  database: "#38bdf8",
  services: "#f59e0b",
};

function buildStandaloneSvg(diagram: ArchitectureDiagramResponse): string {
  const width = 960;
  const height = 420;
  const nodeMap = new Map(diagram.nodes.map((n) => [n.id, n]));
  const boxW = 210;
  const boxH = 88;

  const edgesSvg = diagram.edges
    .map((e) => {
      const s = nodeMap.get(e.source);
      const t = nodeMap.get(e.target);
      if (!s || !t) return "";
      const x1 = s.x + boxW;
      const y1 = s.y + boxH / 2;
      const x2 = t.x;
      const y2 = t.y + boxH / 2;
      const color = e.uncertain ? "#f59e0b" : "#c7ff35";
      const dash = e.uncertain ? ' stroke-dasharray="6 4"' : "";
      const mx = (x1 + x2) / 2;
      const my = (y1 + y2) / 2 - 8;
      return (
        `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${color}" stroke-width="2"${dash} />` +
        `<text x="${mx}" y="${my}" fill="${color}" font-family="monospace" font-size="11" text-anchor="middle">${e.relation}</text>`
      );
    })
    .join("\n");

  const nodesSvg = diagram.nodes
    .map((n) => {
      const color = LAYER_COLORS[n.layer] || "#ff7a18";
      return (
        `<g transform="translate(${n.x}, ${n.y})">` +
        `<rect width="${boxW}" height="${boxH}" rx="10" fill="#12171e" stroke="${color}" stroke-width="2" />` +
        `<text x="14" y="28" fill="#ffffff" font-family="sans-serif" font-size="14" font-weight="bold">${n.label}</text>` +
        `<text x="14" y="48" fill="${color}" font-family="monospace" font-size="11">${n.layer} (${n.file_count} files)</text>` +
        `<text x="14" y="68" fill="#aab2b9" font-family="monospace" font-size="10">${n.sample_files[0] ?? ""}</text>` +
        `</g>`
      );
    })
    .join("\n");

  return `<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">
  <rect width="${width}" height="${height}" fill="#090b0d" />
  <text x="24" y="30" fill="#f4f6f7" font-family="sans-serif" font-size="15" font-weight="bold">REPOSYN Architecture — ${diagram.repository}</text>
  ${edgesSvg}
  ${nodesSvg}
</svg>`;
}

export const ArchitectureDiagramView: React.FC<Props> = ({ diagram }) => {
  const flowNodes: Node[] = useMemo(
    () =>
      diagram.nodes.map((n) => {
        const accent = LAYER_COLORS[n.layer] || "#ff7a18";
        return {
          id: n.id,
          position: { x: n.x, y: n.y },
          data: {
            label: (
              <div className="text-left space-y-1">
                <div className="text-xs font-bold text-white">{n.label}</div>
                <div className="text-[10px] font-mono-code" style={{ color: accent }}>
                  {n.layer} · {n.file_count} file(s)
                </div>
                {n.sample_files[0] && (
                  <div className="text-[10px] font-mono-code text-[#aab2b9] truncate max-w-[180px]">
                    {n.sample_files[0]}
                  </div>
                )}
              </div>
            ),
          },
          style: {
            background: "#12171e",
            border: `1.5px solid ${accent}`,
            borderRadius: "10px",
            padding: "10px 12px",
            width: 215,
          },
        };
      }),
    [diagram.nodes]
  );

  const flowEdges: Edge[] = useMemo(
    () =>
      diagram.edges.map((e) => ({
        id: e.id,
        source: e.source,
        target: e.target,
        label: e.uncertain ? `${e.relation} (uncertain)` : e.relation,
        animated: !e.uncertain,
        markerEnd: { type: MarkerType.ArrowClosed, color: e.uncertain ? "#f59e0b" : "#c7ff35" },
        style: {
          stroke: e.uncertain ? "#f59e0b" : "#c7ff35",
          strokeWidth: 2,
          strokeDasharray: e.uncertain ? "6 4" : undefined,
        },
        labelStyle: { fill: e.uncertain ? "#f59e0b" : "#c7ff35", fontSize: 10 },
        labelBgStyle: { fill: "#090b0d" },
      })),
    [diagram.edges]
  );

  const handleExportSvg = () => {
    const svg = buildStandaloneSvg(diagram);
    const blob = new Blob([svg], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${diagram.repository.replace("/", "-")}-architecture.svg`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleExportPng = () => {
    const svg = buildStandaloneSvg(diagram);
    const img = new Image();
    const svgBlob = new Blob([svg], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(svgBlob);
    img.onload = () => {
      const canvas = document.createElement("canvas");
      canvas.width = 960;
      canvas.height = 420;
      const ctx = canvas.getContext("2d");
      if (ctx) {
        ctx.drawImage(img, 0, 0);
        const pngUrl = canvas.toDataURL("image/png");
        const a = document.createElement("a");
        a.href = pngUrl;
        a.download = `${diagram.repository.replace("/", "-")}-architecture.png`;
        a.click();
      }
      URL.revokeObjectURL(url);
    };
    img.src = url;
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-[#aab2b9]">
          Generated from {diagram.total_files_scanned} indexed file(s), imports, and config. Solid green = import-verified; dashed amber = inferred (uncertain).
        </p>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleExportSvg}
            className="px-3 py-1.5 rounded-lg bg-[#141a21] border border-[#222933] hover:border-[#ff7a18]/60 text-xs font-mono-code text-white inline-flex items-center gap-1.5"
          >
            <Download size={13} className="text-[#ff7a18]" />
            <span>Export SVG</span>
          </button>
          <button
            type="button"
            onClick={handleExportPng}
            className="px-3 py-1.5 rounded-lg bg-[#141a21] border border-[#222933] hover:border-[#c7ff35]/60 text-xs font-mono-code text-white inline-flex items-center gap-1.5"
          >
            <Download size={13} className="text-[#c7ff35]" />
            <span>Export PNG</span>
          </button>
        </div>
      </div>

      {diagram.nodes.length === 0 ? (
        <div className="h-72 rounded-xl border border-[#222933] bg-[#090b0d] flex items-center justify-center text-xs text-[#6f7883]">
          No frontend, backend, database, or service layers detected in indexed files yet.
        </div>
      ) : (
        <div className="h-[420px] rounded-xl border border-[#222933] bg-[#090b0d] overflow-hidden">
          <ReactFlow nodes={flowNodes} edges={flowEdges} fitView>
            <Background color="#1d242e" gap={20} />
            <Controls />
          </ReactFlow>
        </div>
      )}

      {diagram.edges.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-xs">
          {diagram.edges.map((e) => (
            <div
              key={e.id}
              className="p-3 rounded-lg bg-[#090b0d] border border-[#222933] flex items-start justify-between gap-2"
            >
              <div>
                <span className="font-mono-code text-white">
                  {e.source} → {e.target}
                </span>
                <p className="text-[11px] text-[#aab2b9] mt-0.5">{e.evidence}</p>
              </div>
              <span
                className={`px-2 py-0.5 rounded font-mono-code text-[10px] shrink-0 ${
                  e.uncertain
                    ? "bg-amber-500/10 border border-amber-500/40 text-amber-300"
                    : "bg-[#c7ff35]/10 border border-[#c7ff35]/40 text-[#c7ff35]"
                }`}
              >
                {e.uncertain ? "uncertain" : "verified"}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
