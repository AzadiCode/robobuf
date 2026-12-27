import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Category, EditorMode, NodeSpec, Validation, WFEdge, WFNode, Workflow } from "./types";
import { Icon } from "./icons";

export const NODE_W = 236;
export const HEADER = 46;
export const TOP = 22;
export const ROW = 24;

type RightPort = { key: string; label: string; kind: "branch" | "data"; data_type?: string; isError?: boolean };

export function getRightPorts(spec: NodeSpec, showError: boolean, hasErrorEdge = false): RightPort[] {
  const branches = spec.outputs.filter((p) => p.kind === "branch");
  const datas = spec.outputs.filter((p) => p.kind === "data");
  const rows: RightPort[] = [];
  if (branches.length) {
    rows.push(...branches.map((b) => ({ key: b.key, label: b.label, kind: "branch" as const })));
  } else {
    rows.push({ key: "exec", label: spec.entry ? "شروع" : "ادامه", kind: "branch" });
  }
  if (showError || hasErrorEdge) rows.push({ key: "error", label: "خطا", kind: "branch", isError: true });
  rows.push(...datas.map((d) => ({ key: d.key, label: d.label, kind: "data" as const, data_type: d.data_type })));
  return rows;
}

export function nodeHeight(spec: NodeSpec, rightRows: RightPort[]): number {
  const rows = Math.max(1 + spec.inputs.length, rightRows.length);
  return HEADER + (rows + 1) * ROW;
}

type Props = {
  workflow: Workflow;
  specs: Map<string, NodeSpec>;
  categories: Category[];
  mode: EditorMode;
  selected: Set<string>;
  selectedEdgeId: string | null;
  validation: Validation | null;
  runVisited: string[];
  runFailedNode: string | null;
  fitKey: string;
  onSelectNodes: (ids: string[], additive?: boolean) => void;
  onSelectEdge: (id: string | null) => void;
  onBeginDrag: () => void;
  onMoveNodes: (moves: { id: string; x: number; y: number }[]) => void;
  onAddEdge: (source: string, sourceHandle: string, target: string, targetHandle: string) => void;
  onDropAdd: (type: string, pos: { x: number; y: number }) => void;
  onViewCenter?: (center: { x: number; y: number }) => void;
  mobile?: boolean;
  onNodeTap?: (id: string) => void;
};

type View = { x: number; y: number; k: number };

const EDGE_COLORS: Record<string, string> = {
  exec: "#4f8ff7",
  conditional: "#a78bfa",
  data: "#34d399",
};

function markerId(kind: string, selected: boolean): string {
  if (selected) return "arrow-selected";
  if (kind === "data") return "arrow-data";
  if (kind === "conditional") return "arrow-cond";
  return "arrow-exec";
}

export default function Canvas(props: Props) {
  const { workflow, specs, categories, mode, selected, selectedEdgeId, validation, runVisited, runFailedNode, fitKey } = props;
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [view, setView] = useState<View>({ x: 80, y: 60, k: 1 });
  const viewRef = useRef(view);
  viewRef.current = view;
  const [connecting, setConnecting] = useState<{ source: string; handle: string; kind: "branch" | "data"; x: number; y: number } | null>(null);
  const connectingRef = useRef(connecting);
  connectingRef.current = connecting;

  const nodeById = useMemo(() => new Map(workflow.nodes.map((n) => [n.id, n])), [workflow.nodes]);
  const catById = useMemo(() => new Map(categories.map((c) => [c.id, c])), [categories]);
  const issuesByNode = useMemo(() => {
    const errors = new Map<string, number>();
    const warnings = new Map<string, number>();
    validation?.errors.forEach((e) => e.node_id && errors.set(e.node_id, (errors.get(e.node_id) || 0) + 1));
    validation?.warnings.forEach((w) => w.node_id && warnings.set(w.node_id, (warnings.get(w.node_id) || 0) + 1));
    return { errors, warnings };
  }, [validation]);

  const fitView = useCallback(
    (animate = false) => {
      const el = containerRef.current;
      if (!el) return;
      const rect = el.getBoundingClientRect();
      const nodes = workflow.nodes;
      if (!nodes.length) {
        setView({ x: 80, y: 60, k: 1 });
        return;
      }
      let minX = Infinity,
        minY = Infinity,
        maxX = -Infinity,
        maxY = -Infinity;
      nodes.forEach((n) => {
        const spec = specs.get(n.type);
        const rows = spec ? getRightPorts(spec, false) : [];
        const h = spec ? nodeHeight(spec, rows) : 110;
        minX = Math.min(minX, n.pos.x);
        minY = Math.min(minY, n.pos.y);
        maxX = Math.max(maxX, n.pos.x + NODE_W);
        maxY = Math.max(maxY, n.pos.y + h);
      });
      const pad = 70;
      const w = Math.max(100, maxX - minX + pad * 2);
      const h = Math.max(100, maxY - minY + pad * 2);
      const k = Math.min(1.05, Math.max(0.25, Math.min(rect.width / w, rect.height / h)));
      const x = (rect.width - (maxX - minX) * k) / 2 - minX * k;
      const y = Math.max(24, (rect.height - (maxY - minY) * k) / 2 - minY * k);
      const next = { x, y, k };
      if (animate) setView(next);
      else setView(next);
    },
    [workflow.nodes, specs]
  );

  // در موبایل: تمرکز روی بلوک شروع با بزرگ‌نمایی خوانا (به‌جای نمای کلی ریز)
  const focusEntry = useCallback(() => {
    const el = containerRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const nodes = workflow.nodes;
    if (!nodes.length) return;
    const incoming = new Set(workflow.edges.filter((e) => e.kind !== "data").map((e) => e.target));
    const entry =
      nodes.find((n) => n.type === "start") ||
      nodes.find((n) => specs.get(n.type)?.entry) ||
      nodes.find((n) => !incoming.has(n.id)) ||
      nodes[0];
    const k = rect.width < 480 ? 0.9 : 0.95;
    const x = rect.width / 2 - (entry.pos.x + NODE_W / 2) * k;
    const y = 88 - entry.pos.y * k;
    setView({ x, y, k });
  }, [workflow.nodes, workflow.edges, specs]);

  // برازش اولیه هنگام باز شدن پروژه یا بارگذاری قالب
  useEffect(() => {
    const id = window.setTimeout(() => {
      if (props.mobile) focusEntry();
      else fitView();
    }, 30);
    return () => window.clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fitKey]);

  // گزارش مرکز دید به والد برای افزودن بلوک از کتابخانه
  useEffect(() => {
    const el = containerRef.current;
    if (!el || !props.onViewCenter) return;
    const rect = el.getBoundingClientRect();
    props.onViewCenter({
      x: (rect.width / 2 - view.x) / view.k,
      y: (rect.height / 2 - view.y) / view.k,
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view, props.onViewCenter]);

  const zoomAt = (clientX: number, clientY: number, factor: number) => {
    const el = containerRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const v = viewRef.current;
    const k = Math.min(2.2, Math.max(0.25, v.k * factor));
    const px = clientX - rect.left;
    const py = clientY - rect.top;
    const wx = (px - v.x) / v.k;
    const wy = (py - v.y) / v.k;
    setView({ k, x: px - wx * k, y: py - wy * k });
  };

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      zoomAt(e.clientX, e.clientY, e.deltaY < 0 ? 1.1 : 0.9);
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const toWorld = (clientX: number, clientY: number) => {
    const el = containerRef.current;
    const rect = el?.getBoundingClientRect();
    const v = viewRef.current;
    const left = rect?.left || 0;
    const top = rect?.top || 0;
    return { x: (clientX - left - v.x) / v.k, y: (clientY - top - v.y) / v.k };
  };

  // --- Pan / Pinch ---
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const gesture = useRef<any>(null);

  const onBackgroundPointerDown = (e: React.PointerEvent) => {
    const target = e.target as HTMLElement;
    if (target.closest(".node, .canvas-toolbar, .canvas-legend, .canvas-empty, button, input, textarea, select")) return;
    if (e.button === 2) return;
    props.onSelectEdge(null);
    if (!e.shiftKey) props.onSelectNodes([]);
    pointerCapture(e);
    pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const map = pointers.current;
    if (map.size === 1) {
      gesture.current = { type: "pan", sx: e.clientX, sy: e.clientY, vx: viewRef.current.x, vy: viewRef.current.y };
    } else if (map.size === 2) {
      const pts = Array.from(map.values());
      const dist = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y) || 1;
      gesture.current = {
        type: "pinch",
        dist,
        cx: (pts[0].x + pts[1].x) / 2,
        cy: (pts[0].y + pts[1].y) / 2,
        vx: viewRef.current.x,
        vy: viewRef.current.y,
        k: viewRef.current.k,
      };
    }
  };

  const pointerCapture = (e: React.PointerEvent) => {
    try {
      containerRef.current?.setPointerCapture(e.pointerId);
    } catch {
      /* ignore */
    }
  };

  const onBackgroundPointerMove = (e: React.PointerEvent) => {
    if (pointers.current.has(e.pointerId)) pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const g = gesture.current;
    if (!g) return;
    if (g.type === "pan") {
      setView({ k: viewRef.current.k, x: g.vx + (e.clientX - g.sx), y: g.vy + (e.clientY - g.sy) });
    } else if (g.type === "pinch" && pointers.current.size >= 2) {
      const pts = Array.from(pointers.current.values());
      const dist = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y) || 1;
      const cx = (pts[0].x + pts[1].x) / 2;
      const cy = (pts[0].y + pts[1].y) / 2;
      const el = containerRef.current;
      const rect = el?.getBoundingClientRect();
      const left = rect?.left || 0;
      const top = rect?.top || 0;
      const k = Math.min(2.2, Math.max(0.25, g.k * (dist / g.dist)));
      const wx = (g.cx - left - g.vx) / g.k;
      const wy = (g.cy - top - g.vy) / g.k;
      setView({ k, x: cx - left - wx * k, y: cy - top - wy * k });
    }
  };

  const onBackgroundPointerUp = (e: React.PointerEvent) => {
    pointers.current.delete(e.pointerId);
    if (pointers.current.size === 0) gesture.current = null;
    else if (pointers.current.size === 1) {
      const remaining = Array.from(pointers.current.values())[0];
      gesture.current = { type: "pan", sx: remaining.x, sy: remaining.y, vx: viewRef.current.x, vy: viewRef.current.y };
    }
  };

  // --- Node drag ---
  const dragState = useRef<any>(null);

  const onNodePointerDown = (e: React.PointerEvent, node: WFNode) => {
    const target = e.target as HTMLElement;
    if (target.closest(".port, .node-action")) return;
    if (e.button !== 0) return;
    e.stopPropagation();
    const additive = e.shiftKey || e.ctrlKey || e.metaKey;
    let ids = Array.from(selected);
    if (additive) {
      if (selected.has(node.id)) ids = ids.filter((i) => i !== node.id);
      else ids = [...ids, node.id];
      props.onSelectNodes(ids, false);
    } else if (!selected.has(node.id)) {
      ids = [node.id];
      props.onSelectNodes([node.id]);
      props.onSelectEdge(null);
    }
    const origins: Record<string, { x: number; y: number }> = {};
    ids.forEach((id) => {
      const n = nodeById.get(id);
      if (n) origins[id] = { x: n.pos.x, y: n.pos.y };
    });
    if (!origins[node.id]) origins[node.id] = { x: node.pos.x, y: node.pos.y };
    dragState.current = { ids: Object.keys(origins), origins, sx: e.clientX, sy: e.clientY, moved: false, nodeId: node.id };
    try {
      (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    } catch {
      /* ignore */
    }
  };

  const onNodePointerMove = (e: React.PointerEvent) => {
    const d = dragState.current;
    if (!d) return;
    const dx = (e.clientX - d.sx) / viewRef.current.k;
    const dy = (e.clientY - d.sy) / viewRef.current.k;
    if (!d.moved) {
      if (Math.abs(dx) < 3 && Math.abs(dy) < 3) return;
      d.moved = true;
      props.onBeginDrag();
    }
    props.onMoveNodes(d.ids.map((id: string) => ({ id, x: d.origins[id].x + dx, y: d.origins[id].y + dy })));
  };

  const onNodePointerUp = () => {
    const d = dragState.current;
    dragState.current = null;
    if (d && !d.moved && props.onNodeTap) props.onNodeTap(d.nodeId);
  };

  const onNodePointerCancel = () => {
    dragState.current = null;
  };

  // --- Connection drag ---
  const startConnect = (e: React.PointerEvent, source: string, handle: string, kind: "branch" | "data") => {
    e.stopPropagation();
    e.preventDefault();
    const node = nodeById.get(source);
    const spec = node ? specs.get(node.type) : undefined;
    if (!node || !spec) return;
    const showError = mode === "pro" || workflow.edges.some((x) => x.source === source && x.sourceHandle === "error");
    const rows = getRightPorts(spec, showError);
    const idx = Math.max(0, rows.findIndex((r) => r.key === handle));
    const pt = { x: node.pos.x + NODE_W, y: node.pos.y + HEADER + TOP + idx * ROW };
    setConnecting({ source, handle, kind, x: pt.x, y: pt.y });
  };

  useEffect(() => {
    if (!connecting) return;
    const onMove = (e: PointerEvent) => {
      const w = toWorld(e.clientX, e.clientY);
      setConnecting((c) => (c ? { ...c, x: w.x, y: w.y } : c));
    };
    const onUp = (e: PointerEvent) => {
      const c = connectingRef.current;
      setConnecting(null);
      if (!c) return;
      const el = document.elementFromPoint(e.clientX, e.clientY) as HTMLElement | null;
      const inputPort = el?.closest("[data-input-port]") as HTMLElement | null;
      if (!inputPort) return;
      const target = inputPort.dataset.node || "";
      const targetHandle = inputPort.dataset.handle || "";
      const inputKind = inputPort.dataset.kind || "branch";
      if (!target || target === c.source) return;
      if (c.kind === "branch" && inputKind === "branch") props.onAddEdge(c.source, c.handle, target, "exec");
      else if (c.kind === "data" && inputKind === "data") props.onAddEdge(c.source, c.handle, target, targetHandle);
    };
    const onCancel = () => setConnecting(null);
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("pointercancel", onCancel);
    return () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("pointercancel", onCancel);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [connecting !== null]);

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    const typ = e.dataTransfer.getData("application/x-node-type");
    if (!typ) return;
    const w = toWorld(e.clientX, e.clientY);
    props.onDropAdd(typ, { x: w.x - NODE_W / 2, y: w.y - 30 });
  };

  // --- محاسبه نقاط اتصال ---
  const portPoint = (node: WFNode, spec: NodeSpec, handle: string, side: "out" | "in"): { x: number; y: number } => {
    if (side === "in") {
      if (handle === "exec") return { x: node.pos.x, y: node.pos.y + HEADER + TOP };
      const idx = spec.inputs.findIndex((p) => p.key === handle);
      if (idx < 0) return { x: node.pos.x, y: node.pos.y + HEADER + TOP };
      return { x: node.pos.x, y: node.pos.y + HEADER + TOP + (1 + idx) * ROW };
    }
    const hasErrorEdge = workflow.edges.some((x) => x.source === node.id && x.sourceHandle === "error");
    const rows = getRightPorts(spec, mode === "pro" || hasErrorEdge, hasErrorEdge);
    let idx = rows.findIndex((r) => r.key === handle);
    if (idx < 0) idx = 0;
    return { x: node.pos.x + NODE_W, y: node.pos.y + HEADER + TOP + idx * ROW };
  };

  const edgePath = (sx: number, sy: number, tx: number, ty: number) => {
    const dx = Math.max(46, Math.abs(tx - sx) * 0.45);
    return `M ${sx} ${sy} C ${sx + dx} ${sy}, ${tx - dx} ${ty}, ${tx} ${ty}`;
  };

  const renderedEdges = useMemo(() => {
    const out: { edge: WFEdge; d: string; sx: number; sy: number; tx: number; ty: number; color: string }[] = [];
    workflow.edges.forEach((edge) => {
      const src = nodeById.get(edge.source);
      const tgt = nodeById.get(edge.target);
      if (!src || !tgt) return;
      const sSpec = specs.get(src.type);
      const tSpec = specs.get(tgt.type);
      if (!sSpec || !tSpec) return;
      const sp = portPoint(src, sSpec, edge.sourceHandle, "out");
      const tp = portPoint(tgt, tSpec, edge.targetHandle || "exec", "in");
      const color = edge.kind === "data" ? EDGE_COLORS.data : edge.kind === "conditional" ? (edge.sourceHandle === "error" ? "#f87171" : EDGE_COLORS.conditional) : EDGE_COLORS.exec;
      out.push({ edge, d: edgePath(sp.x, sp.y, tp.x, tp.y), sx: sp.x, sy: sp.y, tx: tp.x, ty: tp.y, color });
    });
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workflow.edges, workflow.nodes, specs, mode]);

  const connectingOrigin = useMemo(() => {
    if (!connecting) return null;
    const node = nodeById.get(connecting.source);
    const spec = node ? specs.get(node.type) : undefined;
    if (!node || !spec) return null;
    return portPoint(node, spec, connecting.handle, "out");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [connecting?.source, connecting?.handle, nodeById, specs, mode]);

  const visitedSet = useMemo(() => new Set(runVisited), [runVisited]);

  const gridSize = 26 * view.k;
  const gridStyle: React.CSSProperties = {
    backgroundSize: `${gridSize}px ${gridSize}px`,
    backgroundPosition: `${view.x}px ${view.y}px`,
  };

  return (
    <div
      ref={containerRef}
      className={"canvas" + (connecting ? " connecting" : "")}
      dir="ltr"
      style={gridStyle}
      onPointerDown={onBackgroundPointerDown}
      onPointerMove={onBackgroundPointerMove}
      onPointerUp={onBackgroundPointerUp}
      onPointerCancel={onBackgroundPointerUp}
      onDragOver={(e) => e.preventDefault()}
      onDrop={onDrop}
      data-mode={mode}
    >
      <div className="canvas-world" style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.k})` }}>
        <svg className="edges-layer" width="1" height="1" style={{ overflow: "visible" }}>
          <defs>
            <marker id="arrow-exec" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M 0 0 L 10 5 L 0 10 z" fill={EDGE_COLORS.exec} />
            </marker>
            <marker id="arrow-cond" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M 0 0 L 10 5 L 0 10 z" fill={EDGE_COLORS.conditional} />
            </marker>
            <marker id="arrow-data" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M 0 0 L 10 5 L 0 10 z" fill={EDGE_COLORS.data} />
            </marker>
            <marker id="arrow-selected" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M 0 0 L 10 5 L 0 10 z" fill="#ffffff" />
            </marker>
          </defs>
          {renderedEdges.map(({ edge, d, color }) => {
            const isSel = edge.id === selectedEdgeId;
            const hasIssue = validation?.errors.some((e) => e.edge_id === edge.id);
            const stroke = hasIssue ? "#f87171" : isSel ? "#ffffff" : color;
            return (
              <g key={edge.id} data-edge-id={edge.id}>
                <path
                  d={d}
                  fill="none"
                  stroke="transparent"
                  strokeWidth={16}
                  className="edge-hit"
                  onPointerDown={(e) => {
                    e.stopPropagation();
                    props.onSelectEdge(edge.id);
                    props.onSelectNodes([]);
                  }}
                />
                <path
                  d={d}
                  fill="none"
                  stroke={stroke}
                  strokeWidth={isSel ? 3 : 2}
                  strokeDasharray={edge.kind === "data" ? "6 5" : undefined}
                  markerEnd={`url(#${markerId(edge.kind, isSel)})`}
                  pointerEvents="none"
                />
              </g>
            );
          })}
          {connecting && connectingOrigin && (
            <path
              d={edgePath(connectingOrigin.x, connectingOrigin.y, connecting.x, connecting.y)}
              fill="none"
              stroke={connecting.kind === "data" ? EDGE_COLORS.data : EDGE_COLORS.exec}
              strokeWidth={2}
              strokeDasharray="5 5"
              pointerEvents="none"
            />
          )}
        </svg>

        {workflow.nodes.map((node) => {
          const spec = specs.get(node.type);
          if (!spec) {
            return (
              <div key={node.id} className="node node-unknown" style={{ left: node.pos.x, top: node.pos.y, width: NODE_W }}>
                <div className="node-head">
                  <span className="node-title">نوع ناشناخته: {node.type}</span>
                </div>
              </div>
            );
          }
          const cat = catById.get(spec.category);
          const color = cat?.color || "#3b82f6";
          const hasErrorEdge = workflow.edges.some((x) => x.source === node.id && x.sourceHandle === "error");
          const showError = mode === "pro" || hasErrorEdge;
          const rightRows = getRightPorts(spec, showError, hasErrorEdge);
          const errCount = issuesByNode.errors.get(node.id) || 0;
          const warnCount = issuesByNode.warnings.get(node.id) || 0;
          const isSelected = selected.has(node.id);
          const ran = visitedSet.has(node.id);
          const failed = runFailedNode === node.id;
          const cls = [
            "node",
            isSelected ? "selected" : "",
            ran ? "ran" : "",
            failed ? "failed" : "",
            errCount ? "has-error" : "",
            node.group ? "grouped" : "",
          ].join(" ");
          const nodeBoxH = nodeHeight(spec, rightRows);
          return (
            <div
              key={node.id}
              className={cls}
              data-node-id={node.id}
              dir="rtl"
              style={{ left: node.pos.x, top: node.pos.y, width: NODE_W, height: nodeBoxH }}
              onPointerDown={(e) => onNodePointerDown(e, node)}
              onPointerMove={onNodePointerMove}
              onPointerUp={onNodePointerUp}
              onPointerCancel={onNodePointerCancel}
              onDoubleClick={(e) => {
                e.stopPropagation();
                props.onSelectNodes([node.id]);
              }}
            >
              <div className="node-head" style={{ borderTopColor: color }}>
                <span className="node-icon" style={{ background: `${color}22`, color }}>
                  <Icon name={spec.icon} size={16} />
                </span>
                <div className="node-titles">
                  <div className="node-title" title={node.title}>
                    {node.title}
                  </div>
                  <div className="node-type">
                    {spec.title}
                    {node.group ? <span className="node-group-tag">• {node.group}</span> : null}
                  </div>
                </div>
                {spec.entry ? <span className="node-badge entry">شروع</span> : null}
                {errCount > 0 ? (
                  <span className="node-badge error" title="خطا در تنظیمات">
                    {errCount}
                  </span>
                ) : warnCount > 0 ? (
                  <span className="node-badge warn" title="هشدار">
                    {warnCount}
                  </span>
                ) : null}
              </div>

              {!spec.entry && (
                <div
                  className="port in exec"
                  data-input-port
                  data-node={node.id}
                  data-handle="exec"
                  data-kind="branch"
                  style={{ left: -7, top: HEADER + TOP - 7 }}
                  title="ورودی اجرا"
                />
              )}

              {spec.inputs.map((p, i) => {
                const top = HEADER + TOP + (1 + i) * ROW;
                return (
                  <div key={p.key}>
                    <div
                      className="port in data"
                      data-input-port
                      data-node={node.id}
                      data-handle={p.key}
                      data-kind="data"
                      data-dtype={p.data_type}
                      style={{ left: -7, top: top - 7 }}
                      title={`ورودی داده: ${p.label}`}
                    />
                    <span className="port-label left" style={{ top: top - 9 }}>
                      {p.label}
                    </span>
                  </div>
                );
              })}

              {rightRows.map((p, i) => {
                const top = HEADER + TOP + i * ROW;
                const portCls = p.kind === "data" ? "data" : p.isError ? "error" : "branch";
                const isTempTarget = connecting && connecting.kind === p.kind && (p.kind === "data" || p.key === "exec");
                return (
                  <div key={p.key}>
                    {p.kind === "data" ? (
                      <>
                        <span className="port-label right" style={{ top: top - 9 }}>
                          {p.label}
                        </span>
                        <div
                          className={"port out data" + (isTempTarget ? " target-hint" : "")}
                          data-output-port
                          data-node={node.id}
                          data-handle={p.key}
                          data-kind="data"
                          style={{ right: -7, top: top - 7 }}
                          title={`خروجی داده: ${p.label}`}
                          onPointerDown={(e) => startConnect(e, node.id, p.key, "data")}
                        />
                      </>
                    ) : (
                      <>
                        <span className={"port-label right" + (p.isError ? " err" : "")} style={{ top: top - 9 }}>
                          {p.label}
                        </span>
                        <div
                          className={`port out ${portCls}`}
                          data-output-port
                          data-node={node.id}
                          data-handle={p.key}
                          data-kind="branch"
                          style={{ right: -7, top: top - 7 }}
                          title={`خروجی اجرا: ${p.label}`}
                          onPointerDown={(e) => startConnect(e, node.id, p.key, "branch")}
                        />
                      </>
                    )}
                  </div>
                );
              })}
            </div>
          );
        })}
      </div>

      {workflow.nodes.length === 0 && (
        <div className="canvas-empty" dir="rtl">
          <Icon name="boxes" size={36} />
          <h3>بوم خالی است</h3>
          <p>یک بلوک از کتابخانه انتخاب کنید، از قالب‌ها شروع کنید یا از Copilot بخواهید ربات را بسازد.</p>
        </div>
      )}

      <div className="canvas-toolbar" dir="rtl" onPointerDown={(e) => e.stopPropagation()}>
        <button className="icon-btn mobile-only canvas-start-btn" title="رفتن به بلوک شروع" onClick={focusEntry}>
          <Icon name="play" size={14} />
          <span>شروع</span>
        </button>
        <button className="icon-btn zoom-step" title="بزرگ‌نمایی" onClick={() => zoomAtBy(1.15)}>
          <Icon name="zoom-in" size={16} />
        </button>
        <span className="zoom-label">{Math.round(view.k * 100)}%</span>
        <button className="icon-btn zoom-step" title="کوچک‌نمایی" onClick={() => zoomAtBy(0.87)}>
          <Icon name="zoom-out" size={16} />
        </button>
        <button className="icon-btn" title="نمای کلی (برازش با صفحه)" onClick={() => fitView()}>
          <Icon name="maximize" size={16} />
        </button>
      </div>

      <div className="canvas-legend" dir="rtl" onPointerDown={(e) => e.stopPropagation()}>
        <span>
          <i style={{ background: EDGE_COLORS.exec }} /> اجرا
        </span>
        <span>
          <i style={{ background: EDGE_COLORS.conditional }} /> شرط
        </span>
        {mode === "pro" && (
          <span>
            <i className="dashed" style={{ background: EDGE_COLORS.data }} /> داده
          </span>
        )}
      </div>
    </div>
  );

  function zoomAtBy(factor: number) {
    const el = containerRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    zoomAt(rect.left + rect.width / 2, rect.top + rect.height / 2, factor);
  }
}
