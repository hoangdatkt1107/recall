"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import ForceGraph2D from "react-force-graph-2d";
import { apiJson } from "@/lib/api";
import { t } from "@/lib/i18n";

interface GNode {
  id: string;
  title: string;
  type: string;
  cluster: number;
  degree: number;
}
interface GEdge {
  source: string;
  target: string;
  weight: number;
}
interface GraphData {
  nodes: GNode[];
  edges: GEdge[];
}

// Distinct cluster palette (colorblind-friendly)
const PALETTE = [
  "#7c3aed", "#0d9488", "#d97706", "#dc2626", "#2563eb",
  "#db2777", "#65a30d", "#0891b2", "#9333ea", "#ea580c",
];

const linkId = (v: unknown): string =>
  typeof v === "object" && v !== null ? (v as { id: string }).id : String(v);

export default function GraphView() {
  const router = useRouter();
  const [data, setData] = useState<GraphData | null>(null);
  const [selected, setSelected] = useState<GNode | null>(null);
  const [hoverId, setHoverId] = useState<string | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const fgRef = useRef<any>(null);
  const [size, setSize] = useState({ width: 800, height: 600 });

  useEffect(() => {
    apiJson<GraphData>("/graph").then(setData).catch(() => setData({ nodes: [], edges: [] }));
  }, []);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const observer = new ResizeObserver(() =>
      setSize({ width: el.clientWidth, height: el.clientHeight })
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  // Stronger similarity -> shorter spring, so related docs sit visibly closer
  useEffect(() => {
    const fg = fgRef.current;
    if (!fg || !data) return;
    fg.d3Force("link")?.distance((l: { weight?: number }) => 220 - (l.weight ?? 0.55) * 250);
    fg.d3Force("charge")?.strength(-160);
  }, [data]);

  const graphData = useMemo(
    () =>
      data
        ? {
            nodes: data.nodes.map((n) => ({ ...n })),
            links: data.edges.map((e) => ({ ...e })),
          }
        : { nodes: [], links: [] },
    [data]
  );

  const neighborsOf = useCallback(
    (id: string) =>
      (data?.edges ?? [])
        .filter((e) => e.source === id || e.target === id)
        .map((e) => ({
          otherId: e.source === id ? e.target : e.source,
          weight: e.weight,
        }))
        .sort((a, b) => b.weight - a.weight),
    [data]
  );

  const activeId = hoverId ?? selected?.id ?? null;
  const activeNeighborIds = useMemo(
    () => (activeId ? new Set(neighborsOf(activeId).map((n) => n.otherId)) : null),
    [activeId, neighborsOf]
  );

  const nodeById = useMemo(
    () => Object.fromEntries((data?.nodes ?? []).map((n) => [n.id, n])),
    [data]
  );

  const openDoc = (id: string) => router.push(`/app/doc/${id}`);

  return (
    <div className="h-screen flex flex-col">
      <div className="px-8 pt-8 pb-3 flex items-end justify-between">
        <div>
          <h1 className="text-2xl font-semibold">{t("graph.title")}</h1>
          <p className="text-sm text-muted">{t("graph.hint")}</p>
        </div>
        <p className="text-xs text-faint">{t("graph.legend")}</p>
      </div>
      <div className="flex-1 min-h-0 flex">
        <div ref={containerRef} className="flex-1 min-w-0">
          {!data ? (
            <p className="px-8 text-sm text-muted">{t("common.loading")}</p>
          ) : data.nodes.length === 0 ? (
            <p className="px-8 text-sm text-muted">{t("graph.empty")}</p>
          ) : (
            <ForceGraph2D
              ref={fgRef}
              width={size.width}
              height={size.height}
              graphData={graphData}
              nodeId="id"
              nodeLabel={(n: GNode) => `${n.title} (${n.degree} ${t("graph.links")})`}
              linkLabel={(l: { weight?: number }) =>
                `${Math.round((l.weight ?? 0) * 100)}% ${t("graph.similar")}`
              }
              linkWidth={(l: { weight?: number; source: unknown; target: unknown }) => {
                const w = Math.max(0.5, ((l.weight ?? 0.55) - 0.5) * 16);
                if (!activeId) return w;
                const s = linkId(l.source);
                const tg = linkId(l.target);
                return s === activeId || tg === activeId ? w + 1.5 : w * 0.4;
              }}
              linkColor={(l: { source: unknown; target: unknown }) => {
                if (!activeId) return "rgba(120,113,108,0.35)";
                const s = linkId(l.source);
                const tg = linkId(l.target);
                return s === activeId || tg === activeId
                  ? "rgba(28,25,23,0.75)"
                  : "rgba(120,113,108,0.12)";
              }}
              linkDirectionalParticles={0}
              onNodeHover={(n) => setHoverId(n ? (n as GNode).id : null)}
              onNodeClick={(n) => setSelected(n as GNode)}
              onBackgroundClick={() => setSelected(null)}
              nodeCanvasObject={(node, ctx, globalScale) => {
                const n = node as GNode & { x?: number; y?: number };
                const x = n.x ?? 0;
                const y = n.y ?? 0;
                const r = 4 + Math.min(n.degree, 6) * 1.4;
                const dimmed =
                  activeId !== null && n.id !== activeId && !activeNeighborIds?.has(n.id);

                ctx.globalAlpha = dimmed ? 0.25 : 1;
                ctx.beginPath();
                ctx.arc(x, y, r, 0, 2 * Math.PI);
                ctx.fillStyle = PALETTE[n.cluster % PALETTE.length];
                ctx.fill();
                if (n.id === selected?.id) {
                  ctx.lineWidth = 2 / globalScale;
                  ctx.strokeStyle = "#1c1917";
                  ctx.stroke();
                }

                const fontSize = 11 / globalScale;
                ctx.font = `${fontSize}px sans-serif`;
                ctx.textAlign = "center";
                ctx.fillStyle = "#44403c";
                const label = n.title.length > 26 ? `${n.title.slice(0, 24)}…` : n.title;
                ctx.fillText(label, x, y + r + fontSize + 2 / globalScale);
                ctx.globalAlpha = 1;
              }}
            />
          )}
        </div>

        {selected && (
          <aside className="w-80 shrink-0 border-l border-line bg-white p-5 overflow-y-auto">
            <div className="flex items-start gap-2 mb-1">
              <span
                className="mt-1 h-3 w-3 rounded-full shrink-0"
                style={{ background: PALETTE[selected.cluster % PALETTE.length] }}
              />
              <h2 className="font-semibold text-sm break-words">{selected.title}</h2>
            </div>
            <p className="text-xs text-faint mb-3">
              {selected.type === "note" ? "📝" : "📄"} · {t("graph.cluster")}{" "}
              {selected.cluster + 1}
            </p>
            <button
              onClick={() => openDoc(selected.id)}
              className="w-full rounded-xl bg-accent text-white py-2 text-sm font-medium mb-4"
            >
              {t("graph.openDoc")}
            </button>

            <h3 className="text-xs font-semibold text-muted uppercase mb-2">
              {t("graph.related")}
            </h3>
            {neighborsOf(selected.id).length === 0 && (
              <p className="text-xs text-faint">{t("graph.noRelated")}</p>
            )}
            <ul className="space-y-2">
              {neighborsOf(selected.id).map(({ otherId, weight }) => {
                const other = nodeById[otherId];
                if (!other) return null;
                const pct = Math.round(weight * 100);
                return (
                  <li key={otherId}>
                    <button
                      onClick={() => setSelected(other)}
                      className="w-full text-left rounded-xl border border-line px-3 py-2 hover:bg-mist"
                    >
                      <p className="text-sm truncate">{other.title}</p>
                      <div className="flex items-center gap-2 mt-1">
                        <div className="flex-1 h-1.5 rounded bg-mist overflow-hidden">
                          <div
                            className="h-full rounded bg-ink"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                        <span className="text-xs text-muted w-9 text-right">{pct}%</span>
                      </div>
                    </button>
                  </li>
                );
              })}
            </ul>
          </aside>
        )}
      </div>
    </div>
  );
}
