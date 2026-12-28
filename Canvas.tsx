import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Category, EditorMode, NodeSpec, Validation, WFEdge, WFNode, Workflow } from "./types";
import { Icon } from "./icons";

export const NODE_W = 168;
export const HEADER = 132;
export const TOP = 22;
export const ROW = 24;
export const SUMMARY_H = 34;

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
  void datas; if (0) rows.push(...datas.map((d) => ({ key: d.key, label: d.label, kind: "data" as const, data_type: d.data_type })));
  return rows;
}

export function nodeHeight(spec: NodeSpec, rightRows: RightPort[], extra = 0): number {
  const rows = Math.max(1 + spec.inputs.length, rightRows.length);
  const n = rightRows.length;
  void rows;
  return HEADER + (n > 1 ? (n + 0.5) * ROW : 0) + (extra || 0);
}

function snippet(v: any, max = 46): string {
  const s = String(v ?? "").replace(/\s+/g, " ").trim();
  return s.length > max ? s.slice(0, max - 1) + "…" : s;
}

/** A short, human-readable preview of what a block does, shown on the node card. */
export function nodeSummary(node: WFNode, spec: NodeSpec): { text: string; icon: string } | null {
  const c = node.config || {};
  const t = node.type;
  if (["send_message", "edit_message", "inline_keyboard", "reply_keyboard"].includes(t)) {
    const txt = snippet(c.text);
    if (txt) return { text: txt, icon: "message" };
    if (Array.isArray(c.buttons) && c.buttons.length) return { text: `${c.buttons.length} ردیف دکمه`, icon: "click" };
    return null;
  }
  if (["input_text", "input_number", "input_file", "confirmation", "selection", "form", "wait_input"].includes(t)) {
    const p = snippet(c.prompt || c.error_message || "");
    if (t === "form") {
      const n = Array.isArray(c.fields) ? c.fields.length : 0;
      return { text: p ? p : `${n} فیلد فرم`, icon: "clipboard-list" };
    }
    return { text: p || "در انتظار پاسخ کاربر", icon: "chat" };
  }
  if (t === "command") return { text: "/" + String(c.command || "start").replace(/^\//, ""), icon: "terminal" };
  if (t === "message_received") return { text: snippet(c.contains) ? `شامل «${snippet(c.contains, 26)}»` : "هر پیام متنی", icon: "message" };
  if (t === "callback_query") return { text: snippet(c.data) ? `داده «${snippet(c.data, 26)}»` : "هر کلیک دکمه", icon: "click" };
  if (t === "if_else" || t === "logic_gate") {
    const n = Array.isArray(c.conditions) ? c.conditions.length : 0;
    return { text: n ? `${n} شرط • ${c.mode === "any" ? "حداقل یکی" : "همه برقرار"}` : "شرطی تعریف نشده", icon: "git-branch" };
  }
  if (t === "switch") return { text: snippet(c.value) || "انتخاب چندحالته", icon: "list-tree" };
  if (t === "delay") return { text: `${c.seconds ?? 5} ثانیه توقف`, icon: "timer" };
  if (t === "loop") return { text: `${c.max_iterations ?? "؟"} بار حداکثر`, icon: "repeat" };
  if (t === "stop_flow") return { text: snippet(c.message) || "پایان گفتگو", icon: "stop" };
  if (["create_record", "get_record", "update_record", "delete_record", "query_records", "count_records"].includes(t)) {
    const table = (c.table || "").toString();
    return { text: table ? `جدول ${table}` : "بدون جدول", icon: "table" };
  }
  if (["set_variable", "get_variable", "update_variable"].includes(t)) {
    return { text: snippet(c.name) ? `${c.name} = ${snippet(c.value ?? "", 22) || "…"}` : "متغیر تعریف نشده", icon: "variable" };
  }
  if (t === "http_request") return { text: `${c.method || "GET"} ${snippet(c.url, 30) || "آدرس نامشخص"}`, icon: "globe" };
  if (t === "ai_request") return { text: snippet(c.prompt) || "درخواست به هوش مصنوعی", icon: "sparkles" };
  if (t === "notify_admin" || t === "broadcast" || t === "activity_log" || t === "error_notify") {
    return { text: snippet(c.text || c.message) || "بدون متن", icon: spec.icon };
  }
  if (t === "register_user") return { text: "ثبت یا به‌روزرسانی کاربر", icon: "user-plus" };
  if (t === "scheduled") return { text: c.kind === "daily" ? `هر روز ${c.time || "09:00"}` : `هر ${c.interval_minutes ?? 60} دقیقه`, icon: "clock" };
  if (t === "start") return { text: "نقطه شروع ربات", icon: "play" };
  if (t === "webhook") return { text: "دریافت درخواست بیرونی", icon: "webhook" };
  if (spec.inputs.length && spec.outputs.length) return { text: `${spec.inputs.length} ورودی • ${spec.outputs.length} خروجی`, icon: spec.icon };
  return null;
}

/** Contextual next-step suggestions for each block type. */
const NEXT_DEFAULTS = ["send_message", "input_text", "inline_keyboard", "if_else", "create_record", "set_variable"];
const NEXT_BY_TYPE: Record<string, string[]> = {
  start: ["send_message", "inline_keyboard", "input_text", "form", "command"],
  command: ["send_message", "inline_keyboard", "input_text"],
  message_received: ["send_message", "if_else", "set_variable"],
  callback_query: ["send_message", "if_else", "edit_message"],
  member_joined: ["send_message", "create_record"],
  scheduled: ["send_message", "query_records"],
  webhook: ["json_select", "set_variable", "send_message"],
  send_message: ["input_text", "inline_keyboard", "if_else", "delay"],
  inline_keyboard: ["message_received", "callback_query", "wait_input"],
  reply_keyboard: ["input_text", "wait_input"],
  input_text: ["if_else", "set_variable", "send_message", "create_record"],
  input_number: ["if_else", "set_variable", "update_variable"],
  input_file: ["set_variable", "send_message"],
  form: ["create_record", "if_else", "send_message", "notify_admin"],
  confirmation: ["if_else", "send_message"],
  selection: ["if_else", "send_message"],
  if_else: ["send_message", "set_variable", "input_text"],
  switch: ["send_message", "set_variable"],
  query_records: ["send_message", "loop", "if_else"],
  create_record: ["send_message", "notify_admin"],
  http_request: ["json_select", "send_message", "if_else"],
  ai_request: ["send_message", "if_else"],
  wait_input: ["if_else", "set_variable", "send_message"],
};

export type QuickAddSuggestion = { type: string; title: string; description: string; icon: string; color: string };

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
  onQuickAdd?: (type: string, afterNodeId: string, handle: string) => void;
  onNodeAction?: (action: "duplicate" | "delete", id: string) => void;
  onQuickStart?: () => void;
  onOpenTemplates?: () => void;
  onOpenDiagnostics?: () => void;
};

type View = { x: number; y: number; k: number };

const EDGE_COLORS: Record<string, string> = {
  exec: "#4a5168",
  conditional: "#4a5168",
  data: "#2fd4a8",
};

export default function Canvas(props: Props) {
  const { workflow, specs, categories, mode, selected, selectedEdgeId, validation, runVisited, runFailedNode, fitKey } = props;
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [view, setView] = useState<View>({ x: 80, y: 60, k: 1 });
  const viewRef = useRef(view);
  viewRef.current = view;
  const [size, setSize] = useState({ w: 800, h: 600 });
  const [connecting, setConnecting] = useState<{ source: string; handle: string; kind: "branch" | "data"; x: number; y: number } | null>(null);
  const connectingRef = useRef(connecting);
  connectingRef.current = connecting;
  const [quickAdd, setQuickAdd] = useState<string | null>(null);
  const [ctxMenu, setCtxMenu] = useState<{ id: string; x: number; y: number } | null>(null);
  const [showMini, setShowMini] = useState(true);
  const animRef = useRef<number | null>(null);

  const nodeById = useMemo(() => new Map(workflow.nodes.map((n) => [n.id, n])), [workflow.nodes]);
  const catById = useMemo(() => new Map(categories.map((c) => [c.id, c])), [categories]);
  const issuesByNode = useMemo(() => {
    const errors = new Map<string, number>();
    const warnings = new Map<string, number>();
    validation?.errors.forEach((e) => e.node_id && errors.set(e.node_id, (errors.get(e.node_id) || 0) + 1));
    validation?.warnings.forEach((w) => w.node_id && warnings.set(w.node_id, (warnings.get(w.node_id) || 0) + 1));
    return { errors, warnings };
  }, [validation]);

  const userAdjusted = useRef(false);
  const fitRef = useRef<() => void>(() => {});
  const arrangeRef = useRef<() => void>(() => {});

  useEffect(() => {
    const onArrange = () => arrangeRef.current();
    window.addEventListener("studio:arrange", onArrange);
    return () => window.removeEventListener("studio:arrange", onArrange);
  }, []);

  const fitView = useCallback(() => {
    const el = containerRef.current;
    if (!el) return;
    userAdjusted.current = false;
    const rect = el.getBoundingClientRect();
    const nodes = workflow.nodes;
    if (!nodes.length) {
      setView({ x: 80, y: 60, k: 1 });
      return;
    }
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    nodes.forEach((n) => {
      const spec = specs.get(n.type);
      const rows = spec ? getRightPorts(spec, false) : [];
      const summary = spec ? nodeSummary(n, spec) : null;
      const h = spec ? nodeHeight(spec, rows, summary ? SUMMARY_H : 0) : 110;
      minX = Math.min(minX, n.pos.x);
      minY = Math.min(minY, n.pos.y);
      maxX = Math.max(maxX, n.pos.x + NODE_W);
      maxY = Math.max(maxY, n.pos.y + h);
    });
    const pad = 70;
    const topSafe = props.mobile ? 56 : 52;
    const w = Math.max(100, maxX - minX + pad * 2);
    const h = Math.max(100, maxY - minY + pad * 2 + topSafe);
    const k = Math.min(1.05, Math.max(0.25, Math.min(rect.width / w, (rect.height - topSafe) / h)));
    const x = rect.width / 2 - ((minX + maxX) / 2) * k;
    const y = topSafe + (rect.height - topSafe) / 2 - ((minY + maxY) / 2) * k;
    setView({ x, y, k });
  }, [workflow.nodes, specs, props.mobile]);

  // On mobile: focus the entry block at a readable zoom instead of a tiny overview.
  const focusEntry = useCallback(() => {
    const el = containerRef.current;
    if (!el) return;
    userAdjusted.current = false;
    const rect = el.getBoundingClientRect();
    const nodes = workflow.nodes;
    if (!nodes.length) return;
    const incoming = new Set(workflow.edges.filter((e) => e.kind !== "data").map((e) => e.target));
    const entry = nodes.find((n) => n.type === "start") || nodes.find((n) => specs.get(n.type)?.entry) || nodes.find((n) => !incoming.has(n.id)) || nodes[0];
    const k = rect.width < 480 ? 0.92 : 0.98;
    const x = rect.width / 2 - (entry.pos.x + NODE_W / 2) * k;
    const y = 96 - entry.pos.y * k;
    setView({ x, y, k });
  }, [workflow.nodes, workflow.edges, specs]);

  useEffect(() => {
    const id = window.setTimeout(() => {
      if (props.mobile) focusEntry();
      else fitView();
    }, 30);
    return () => window.clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fitKey]);

  fitRef.current = () => {
    if (props.mobile) focusEntry();
    else fitView();
  };

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    let fitTimer: number | null = null;
    const ro = new ResizeObserver(() => {
      const r = el.getBoundingClientRect();
      setSize({ w: r.width, h: r.height });
      // Re-frame the workflow when the canvas changes size (e.g. a panel opens) unless the user moved the view.
      if (!userAdjusted.current) {
        if (fitTimer) window.clearTimeout(fitTimer);
        fitTimer = window.setTimeout(() => fitRef.current(), 80);
      }
    });
    ro.observe(el);
    return () => {
      ro.disconnect();
      if (fitTimer) window.clearTimeout(fitTimer);
    };
  }, []);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || !props.onViewCenter) return;
    const rect = el.getBoundingClientRect();
    props.onViewCenter({ x: (rect.width / 2 - view.x) / view.k, y: (rect.height / 2 - view.y) / view.k });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view, props.onViewCenter]);

  const zoomAt = (clientX: number, clientY: number, factor: number) => {
    const el = containerRef.current;
    if (!el) return;
    userAdjusted.current = true;
    const rect = el.getBoundingClientRect();
    const v = viewRef.current;
    const k = Math.min(2.2, Math.max(0.25, v.k * factor));
    const px = clientX - rect.left;
    const py = clientY - rect.top;
    const wx = (px - v.x) / v.k;
    const wy = (py - v.y) / v.k;
    setView({ k, x: px - wx * k, y: py - wy * k });
  };

  const zoomAtBy = (factor: number) => {
    const el = containerRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    zoomAt(rect.left + rect.width / 2, rect.top + rect.height / 2, factor);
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

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setQuickAdd(null);
        setCtxMenu(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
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
    if (target.closest(".node, .canvas-toolbar, .canvas-legend, .canvas-empty, .canvas-status, .canvas-minimap, .quickadd-pop, .ctx-menu, button, input, textarea, select")) return;
    if (e.button === 2) return;
    setQuickAdd(null);
    setCtxMenu(null);
    props.onSelectEdge(null);
    if (!e.shiftKey) props.onSelectNodes([]);
    pointerCapture(e);
    pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const map = pointers.current;
    userAdjusted.current = true;
    if (map.size === 1) {
      gesture.current = { type: "pan", sx: e.clientX, sy: e.clientY, vx: viewRef.current.x, vy: viewRef.current.y };
    } else if (map.size === 2) {
      const pts = Array.from(map.values());
      const dist = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y) || 1;
      gesture.current = { type: "pinch", dist, cx: (pts[0].x + pts[1].x) / 2, cy: (pts[0].y + pts[1].y) / 2, vx: viewRef.current.x, vy: viewRef.current.y, k: viewRef.current.k };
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
    if (target.closest(".port, .node-action, .node-quickadd, .quickadd-pop, .ctx-menu")) return;
    if (e.button !== 0) return;
    e.stopPropagation();
    setCtxMenu(null);
    if (quickAdd && quickAdd !== node.id) setQuickAdd(null);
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

  // --- Connection drag & tap-to-connect ---
  const completeConnection = (c: { source: string; handle: string; kind: "branch" | "data" }, target: string, targetHandle: string, inputKind: string) => {
    if (!target || target === c.source) return;
    if (c.kind === "branch" && inputKind === "branch") props.onAddEdge(c.source, c.handle, target, "exec");
    else if (c.kind === "data" && inputKind === "data") props.onAddEdge(c.source, c.handle, target, targetHandle);
  };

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
    setQuickAdd(null);
    setConnecting({ source, handle, kind, x: pt.x, y: pt.y });
  };

  const onInputPortPointerDown = (e: React.PointerEvent, target: string, targetHandle: string, inputKind: "branch" | "data") => {
    const c = connectingRef.current;
    if (!c) return;
    e.stopPropagation();
    e.preventDefault();
    completeConnection(c, target, targetHandle, inputKind);
    setConnecting(null);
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
      completeConnection(c, inputPort.dataset.node || "", inputPort.dataset.handle || "", inputPort.dataset.kind || "branch");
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

  // --- Port geometry ---
  const portPoint = (node: WFNode, spec: NodeSpec, handle: string, side: "out" | "in"): { x: number; y: number } => {
    if (side === "in") return { x: node.pos.x, y: node.pos.y + HEADER / 2 };
    const hasErrorEdge = workflow.edges.some((x) => x.source === node.id && x.sourceHandle === "error");
    const rows = getRightPorts(spec, mode === "pro" || hasErrorEdge, hasErrorEdge);
    let idx = rows.findIndex((r) => r.key === handle);
    if (idx < 0) idx = 0;
    return { x: node.pos.x + NODE_W, y: node.pos.y + (rows.length > 1 ? HEADER + TOP + idx * ROW : HEADER / 2) };
  };

  const edgePath = (sx: number, sy: number, tx: number, ty: number) => {
    const dx = Math.max(52, Math.abs(tx - sx) * 0.46);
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
      const color = edge.kind === "data" ? EDGE_COLORS.data : edge.kind === "conditional" ? (edge.sourceHandle === "error" ? "#f5657d" : EDGE_COLORS.conditional) : EDGE_COLORS.exec;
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

  // --- Auto layout (layered left-to-right following execution edges) ---
  const autoArrange = () => {
    const nodes = workflow.nodes;
    if (!nodes.length) return;
    const incoming = new Map<string, number>();
    nodes.forEach((n) => incoming.set(n.id, 0));
    workflow.edges.forEach((e) => {
      if (e.kind !== "data" && incoming.has(e.target)) incoming.set(e.target, (incoming.get(e.target) || 0) + 1);
    });
    const layer = new Map<string, number>();
    const queue: string[] = nodes.filter((n) => !(incoming.get(n.id) || 0)).map((n) => n.id);
    if (!queue.length) queue.push(nodes[0].id);
    queue.forEach((id) => layer.set(id, 0));
    let guard = 0;
    while (queue.length && guard++ < 2000) {
      const id = queue.shift()!;
      const l = layer.get(id) || 0;
      workflow.edges.forEach((e) => {
        if (e.kind === "data" || e.source !== id) return;
        const cur = layer.get(e.target);
        if (cur === undefined || cur < l + 1) {
          layer.set(e.target, l + 1);
          queue.push(e.target);
        }
      });
    }
    let maxL = 0;
    nodes.forEach((n) => {
      if (!layer.has(n.id)) layer.set(n.id, 0);
      maxL = Math.max(maxL, layer.get(n.id) || 0);
    });
    const cols: WFNode[][] = Array.from({ length: maxL + 1 }, () => []);
    nodes.forEach((n) => cols[layer.get(n.id) || 0].push(n));
    const gapX = NODE_W + 84;
    const gapY = 64;
    const moves: { id: string; x: number; y: number }[] = [];
    cols.forEach((col, li) => {
      let y = 40;
      col.forEach((n) => {
        const spec = specs.get(n.type);
        const rows = spec ? getRightPorts(spec, false) : [];
        const summary = spec ? nodeSummary(n, spec) : null;
        const h = spec ? nodeHeight(spec, rows, summary ? SUMMARY_H : 0) : 110;
        moves.push({ id: n.id, x: 40 + li * gapX, y });
        y += h + gapY;
      });
    });
    if (!moves.length) return;
    props.onBeginDrag();
    props.onMoveNodes(moves);
    userAdjusted.current = false;
    window.setTimeout(() => fitView(), 30);
  };
  arrangeRef.current = autoArrange;

  // Slide the canvas to a target view (the sample follows the selected block).
  const animateTo = useCallback((target: View) => {
    if (animRef.current) cancelAnimationFrame(animRef.current);
    const from = viewRef.current;
    const t0 = performance.now();
    const step = (t: number) => {
      const p = Math.min(1, (t - t0) / 320);
      const e = 1 - Math.pow(1 - p, 3);
      setView({
        x: from.x + (target.x - from.x) * e,
        y: from.y + (target.y - from.y) * e,
        k: from.k + (target.k - from.k) * e,
      });
      if (p < 1) animRef.current = requestAnimationFrame(step);
    };
    animRef.current = requestAnimationFrame(step);
  }, []);

  // When one block is picked, bring it into view instead of leaving it off-screen.
  const followed = useRef<string | null>(null);
  useEffect(() => {
    if (selected.size !== 1) {
      followed.current = null;
      return;
    }
    const id = Array.from(selected)[0];
    if (followed.current === id) return;
    followed.current = id;
    const el = containerRef.current;
    const node = nodeById.get(id);
    const spec = node ? specs.get(node.type) : undefined;
    if (!el || !node || !spec) return;
    const rows = getRightPorts(spec, mode === "pro");
    const summary = nodeSummary(node, spec);
    const h = nodeHeight(spec, rows, summary ? SUMMARY_H : 0);
    const rect = el.getBoundingClientRect();
    const v = viewRef.current;
    const left = node.pos.x * v.k + v.x;
    const top = node.pos.y * v.k + v.y;
    const w = NODE_W * v.k;
    const hh = h * v.k;
    const pad = 26;
    const inside = left > pad && top > pad && left + w < rect.width - pad && top + hh < rect.height - pad;
    if (inside) return;
    userAdjusted.current = true;
    const safeTop = props.mobile ? 76 : 62;
    animateTo({
      k: v.k,
      x: rect.width / 2 - (node.pos.x + NODE_W / 2) * v.k,
      y: safeTop + (rect.height - safeTop) / 2 - (node.pos.y + h / 2) * v.k,
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected, nodeById, specs, mode]);

  // --- Minimap geometry ---
  const mini = useMemo(() => {
    const nodes = workflow.nodes;
    if (!nodes.length) return null;
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    nodes.forEach((n) => {
      const spec = specs.get(n.type);
      const rows = spec ? getRightPorts(spec, false) : [];
      const summary = spec ? nodeSummary(n, spec) : null;
      const h = spec ? nodeHeight(spec, rows, summary ? SUMMARY_H : 0) : 110;
      minX = Math.min(minX, n.pos.x);
      minY = Math.min(minY, n.pos.y);
      maxX = Math.max(maxX, n.pos.x + NODE_W);
      maxY = Math.max(maxY, n.pos.y + h);
    });
    const vw = size.w / view.k;
    const vh = size.h / view.k;
    const vx = -view.x / view.k;
    const vy = -view.y / view.k;
    minX = Math.min(minX, vx);
    minY = Math.min(minY, vy);
    maxX = Math.max(maxX, vx + vw);
    maxY = Math.max(maxY, vy + vh);
    const pad = 120;
    minX -= pad; minY -= pad; maxX += pad; maxY += pad;
    return { minX, minY, w: maxX - minX, h: maxY - minY, vx, vy, vw, vh };
  }, [workflow.nodes, workflow.edges, specs, view, size]);

  const gridSmall = 24 * view.k;
  const gridMajor = 120 * view.k;
  const gridStyle: React.CSSProperties = {
    backgroundSize: `${gridSmall}px ${gridSmall}px, ${gridMajor}px ${gridMajor}px, ${gridMajor}px ${gridMajor}px`,
    backgroundPosition: `${view.x}px ${view.y}px, ${view.x}px ${view.y}px, ${view.x}px ${view.y}px`,
  };

  const quickNode = quickAdd ? nodeById.get(quickAdd) || null : null;
  const quickSpec = quickNode ? specs.get(quickNode.type) || null : null;
  const quickOptions: QuickAddSuggestion[] = useMemo(() => {
    if (!quickNode || !quickSpec) return [];
    const types = NEXT_BY_TYPE[quickNode.type] || NEXT_DEFAULTS;
    return types
      .map((t) => specs.get(t))
      .filter((s): s is NodeSpec => !!s && !s.entry)
      .map((s) => {
        const cat = catById.get(s.category);
        return { type: s.type, title: s.title, description: s.description, icon: s.icon, color: cat?.color || EDGE_COLORS.exec };
      });
  }, [quickNode, quickSpec, specs, catById]);
  const quickHandle = (() => {
    if (!quickSpec) return "exec";
    const branch = quickSpec.outputs.find((p) => p.kind === "branch");
    return branch ? branch.key : "exec";
  })();

  const errorsCount = validation?.errors.length || 0;
  const warningsCount = validation?.warnings.length || 0;

  // A small Telegram-style preview of the picked block's message.
  const previewNode = selected.size === 1 ? nodeById.get(Array.from(selected)[0]) || null : null;
  const preview = useMemo(() => {
    if (!previewNode) return null;
    const spec = specs.get(previewNode.type);
    if (!spec) return null;
    const c = (previewNode.config || {}) as any;
    const text = String(c.text ?? c.prompt ?? c.message ?? c.caption ?? "").trim();
    const rows = Array.isArray(c.buttons) ? c.buttons : [];
    const buttons: string[] = rows
      .flatMap((row: any) => (Array.isArray(row) ? row : [row]))
      .map((b: any) => (typeof b === "string" ? b : b?.text))
      .filter(Boolean)
      .slice(0, 4);
    if (!text && !buttons.length) return null;
    return { text, buttons };
  }, [previewNode, specs]);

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
      onContextMenu={(e) => e.preventDefault()}
      data-mode={mode}
    >
      <div className="canvas-world" style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.k})` }}>
        <svg className="edges-layer" width="1" height="1" style={{ overflow: "visible" }}>
          {renderedEdges.map(({ edge, d, color }) => {
            const isSel = edge.id === selectedEdgeId;
            const hasIssue = validation?.errors.some((e) => e.edge_id === edge.id);
            const stroke = hasIssue ? "var(--err)" : isSel ? "var(--accent2)" : color;
            return (
              <g key={edge.id} data-edge-id={edge.id} className="edge-group">
                <path
                  d={d}
                  fill="none"
                  stroke="transparent"
                  strokeWidth={18}
                  className="edge-hit"
                  onPointerDown={(e) => {
                    e.stopPropagation();
                    props.onSelectEdge(edge.id);
                    props.onSelectNodes([]);
                    setQuickAdd(null);
                    setCtxMenu(null);
                  }}
                />
                {isSel && <path d={d} fill="none" stroke={color} strokeWidth={9} opacity={0.18} strokeLinecap="round" pointerEvents="none" />}
                <path
                  d={d}
                  fill="none"
                  stroke={stroke}
                  strokeWidth={isSel ? 2.4 : 1.5}
                  strokeLinecap="round"
                  strokeDasharray={edge.kind === "data" ? "6 5" : undefined}
                  className={"edge-static" + (visitedSet.has(edge.source) && visitedSet.has(edge.target) ? " live" : "")}
                  pointerEvents="none"
                />
              </g>
            );
          })}
          {connecting && connectingOrigin && (
            <>
              <path
                d={edgePath(connectingOrigin.x, connectingOrigin.y, connecting.x, connecting.y)}
                fill="none"
                stroke={connecting.kind === "data" ? EDGE_COLORS.data : EDGE_COLORS.exec}
                strokeWidth={7}
                opacity={0.15}
                strokeLinecap="round"
                pointerEvents="none"
              />
              <path
                d={edgePath(connectingOrigin.x, connectingOrigin.y, connecting.x, connecting.y)}
                fill="none"
                stroke={connecting.kind === "data" ? EDGE_COLORS.data : "#8b93ab"}
                strokeWidth={1.8}
                strokeDasharray="6 5"
                strokeLinecap="round"
                pointerEvents="none"
              />
              <circle cx={connecting.x} cy={connecting.y} r={4} fill={connecting.kind === "data" ? EDGE_COLORS.data : EDGE_COLORS.exec} pointerEvents="none" />
            </>
          )}
        </svg>

        {workflow.nodes.map((node) => {
          const spec = specs.get(node.type);
          if (!spec) {
            return (
              <div key={node.id} className="node node-unknown" style={{ left: node.pos.x, top: node.pos.y, width: NODE_W }} dir="rtl">
                <div className="node-head">
                  <span className="node-title">نوع ناشناخته: {node.type}</span>
                </div>
              </div>
            );
          }
          const cat = catById.get(spec.category);
          const color = spec.entry ? "#35e0a1" : cat?.color || "#5b8cff";
          const hasErrorEdge = workflow.edges.some((x) => x.source === node.id && x.sourceHandle === "error");
          const showError = mode === "pro" || hasErrorEdge;
          const rightRows = getRightPorts(spec, showError, hasErrorEdge);
          const errCount = issuesByNode.errors.get(node.id) || 0;
          const warnCount = issuesByNode.warnings.get(node.id) || 0;
          const isSelected = selected.has(node.id);
          const ran = visitedSet.has(node.id);
          const failed = runFailedNode === node.id;
          const summary = nodeSummary(node, spec);
          const cls = ["node", isSelected ? "selected" : "", ran ? "ran" : "", failed ? "failed" : "", errCount ? "has-error" : "", node.group ? "grouped" : ""].join(" ");
          const nodeBoxH = nodeHeight(spec, rightRows, summary ? SUMMARY_H : 0);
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
              onContextMenu={(e) => {
                e.preventDefault();
                e.stopPropagation();
                props.onSelectNodes([node.id]);
                props.onSelectEdge(null);
                setQuickAdd(null);
                setCtxMenu({ id: node.id, x: Math.min(e.clientX, window.innerWidth - 200), y: Math.min(e.clientY, window.innerHeight - 190) });
              }}
            >
              <div className="node-head">
                <span className="node-accent" style={{ background: color }} />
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
                {ran && !failed ? <span className="node-badge ran" title="در شبیه‌سازی اجرا شد">✓</span> : null}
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
                  className={"port in exec" + (connecting && connecting.kind === "branch" ? " target-hint" : "")}
                  data-input-port
                  data-node={node.id}
                  data-handle="exec"
                  data-kind="branch"
                  style={{ left: -6, top: HEADER / 2 - 6 }}
                  title="ورودی اجرا — برای اتصال، کلیک کنید"
                  onPointerDown={(e) => onInputPortPointerDown(e, node.id, "exec", "branch")}
                />
              )}

              {spec.inputs.slice(0, 0).map((p, i) => {
                const top = HEADER + TOP + (1 + i) * ROW;
                return (
                  <div key={p.key}>
                    <div
                      className={"port in data" + (connecting && connecting.kind === "data" ? " target-hint" : "")}
                      data-input-port
                      data-node={node.id}
                      data-handle={p.key}
                      data-kind="data"
                      data-dtype={p.data_type}
                      style={{ left: -7, top: top - 7 }}
                      title={`ورودی داده: ${p.label} — برای اتصال، کلیک کنید`}
                      onPointerDown={(e) => onInputPortPointerDown(e, node.id, p.key, "data")}
                    />
                    <span className="port-label left" style={{ top: top - 9 }}>
                      {p.label}
                    </span>
                  </div>
                );
              })}

              {rightRows.map((p, i) => {
                const top = rightRows.length > 1 ? HEADER + TOP + i * ROW : HEADER / 2;
                const portCls = p.kind === "data" ? "data" : p.isError ? "error" : "branch";
                const isSource = connecting && connecting.source === node.id && connecting.handle === p.key;
                const isTempTarget = connecting && connecting.kind === p.kind && (p.kind === "data" || p.key === "exec");
                return (
                  <div key={p.key}>
                    {p.kind === "data" ? (
                      <>
                        <span className="port-label right" style={{ top: top - 9 }}>
                          {p.label}
                        </span>
                        <div
                          className={"port out data" + (isTempTarget ? " target-hint" : "") + (isSource ? " connect-source" : "")}
                          data-output-port
                          data-node={node.id}
                          data-handle={p.key}
                          data-kind="data"
                          style={{ right: -7, top: top - 7 }}
                          title={`خروجی داده: ${p.label} — بکشید یا کلیک کنید`}
                          onPointerDown={(e) => startConnect(e, node.id, p.key, "data")}
                        />
                      </>
                    ) : (
                      <>
                        {rightRows.length > 1 && (
                          <span className={"port-label right" + (p.isError ? " err" : "")} style={{ top: top - 9 }}>
                            {p.label}
                          </span>
                        )}
                        <div
                          className={`port out ${portCls}${isTempTarget ? " target-hint" : ""}${isSource ? " connect-source" : ""}`}
                          data-output-port
                          data-node={node.id}
                          data-handle={p.key}
                          data-kind="branch"
                          style={{ right: -7, top: top - 7 }}
                          title={`خروجی: ${p.label} — بکشید یا کلیک کنید`}
                          onPointerDown={(e) => startConnect(e, node.id, p.key, "branch")}
                        />
                      </>
                    )}
                  </div>
                );
              })}

              {summary ? (
                <div className="node-summary" title={summary.text}>
                  <Icon name={summary.icon} size={11} />
                  <span>{summary.text}</span>
                </div>
              ) : null}

              {isSelected && !connecting && props.onQuickAdd && (
                <button
                  type="button"
                  className="node-quickadd node-action"
                  style={{ left: NODE_W + 10, top: 12 }}
                  title="افزودن بلوک بعدی (متصل)"
                  onPointerDown={(e) => e.stopPropagation()}
                  onClick={(e) => {
                    e.stopPropagation();
                    setCtxMenu(null);
                    setQuickAdd((cur) => (cur === node.id ? null : node.id));
                  }}
                >
                  <Icon name="plus" size={13} strokeWidth={2.4} />
                </button>
              )}
            </div>
          );
        })}

        {previewNode && preview && (
          <div
            className="tg-preview"
            dir="rtl"
            style={{ left: previewNode.pos.x + NODE_W + 26, top: previewNode.pos.y + 10 }}
          >
            <div className="tp-head">
              <span>پیش‌نمایش پیام</span>
              <span>ربات</span>
            </div>
            {preview.text ? <div className="tp-text">{preview.text}</div> : null}
            {preview.buttons.length > 0 && (
              <div className="tp-btns">
                {preview.buttons.map((b, i) => (
                  <span key={i}>{b}</span>
                ))}
              </div>
            )}
          </div>
        )}
        {quickAdd && quickNode && quickOptions.length > 0 && (
          <div
            className="quickadd-pop"
            style={{ left: quickNode.pos.x + NODE_W + 40, top: Math.max(0, quickNode.pos.y + 6) }}
            onPointerDown={(e) => e.stopPropagation()}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="quickadd-title">
              <Icon name="plus" size={12} /> بلوک بعدی را اضافه کن
            </div>
            {quickOptions.map((opt) => (
              <button
                key={opt.type}
                className="quickadd-item"
                onClick={() => {
                  setQuickAdd(null);
                  props.onQuickAdd?.(opt.type, quickNode.id, quickHandle);
                }}
              >
                <span className="qa-ic" style={{ background: `${opt.color}22`, color: opt.color }}>
                  <Icon name={opt.icon} size={14} />
                </span>
                <span className="qa-body">
                  {opt.title}
                  <small>{opt.description}</small>
                </span>
              </button>
            ))}
            <div className="quickadd-ghost">
              <button
                className="quickadd-item"
                onClick={() => {
                  setQuickAdd(null);
                  props.onQuickAdd?.("send_message", quickNode.id, quickHandle);
                }}
              >
                <span className="qa-ic" style={{ background: "var(--accent-soft)", color: "var(--accent2)" }}>
                  <Icon name="search" size={13} />
                </span>
                <span className="qa-body">سایر بلوک‌ها در کتابخانه…</span>
              </button>
            </div>
          </div>
        )}
      </div>

      {workflow.nodes.length === 0 && (
        <div className="canvas-empty" dir="rtl">
          <div className="canvas-empty-art">
            <Icon name="layout" size={32} />
          </div>
          <h3>بوم خالی است</h3>
          <p>از یک بلوک شروع کنید، یک قالب آماده را انتخاب کنید یا از Copilot بخواهید ربات را بسازد.</p>
          <div className="canvas-empty-actions">
            {props.onQuickStart && (
              <button className="btn primary" onClick={props.onQuickStart}>
                <Icon name="play" size={14} /> افزودن بلوک شروع
              </button>
            )}
            {props.onOpenTemplates && (
              <button className="btn ghost" onClick={props.onOpenTemplates}>
                <Icon name="layers" size={14} /> انتخاب قالب آماده
              </button>
            )}
          </div>
        </div>
      )}

      {!props.mobile && workflow.nodes.length > 0 && (
        <button
          type="button"
          className={"canvas-status" + (errorsCount > 0 ? " err" : warningsCount > 0 ? " warn" : "")}
          onClick={props.onOpenDiagnostics}
          title="وضعیت گردش‌کار — نمایش عیب‌یابی"
        >
          <span className="dot" />
          {errorsCount > 0 ? `${errorsCount} خطا` : warningsCount > 0 ? `${warningsCount} هشدار` : "آماده انتشار"}
          <span className="sep">·</span>
          {workflow.nodes.length} بلوک
          <span className="sep">·</span>
          {workflow.edges.length} اتصال
        </button>
      )}

      <div className="canvas-toolbar" dir="rtl" onPointerDown={(e) => e.stopPropagation()}>
        <button className="icon-btn mobile-only canvas-start-btn" title="رفتن به بلوک شروع" onClick={focusEntry}>
          <Icon name="play" size={14} />
          <span>شروع</span>
        </button>
        <button className="icon-btn zoom-step" title="بزرگ‌نمایی" onClick={() => zoomAtBy(1.15)}>
          <Icon name="zoom-in" size={16} />
        </button>
        <button className="icon-btn zoom-step" title="کوچک‌نمایی" onClick={() => zoomAtBy(0.87)}>
          <Icon name="zoom-out" size={16} />
        </button>
        <span className="zoom-label">{Math.round(view.k * 100)}%</span>
        <button className="icon-btn" title="نمای کلی (برازش با صفحه)" onClick={() => fitView()}>
          <Icon name="maximize" size={16} />
        </button>
        <button className="icon-btn hide-sm" title="چیدمان خودکار بلوک‌ها" onClick={autoArrange} disabled={workflow.nodes.length < 2}>
          <Icon name="layout" size={16} />
        </button>
        <button className={"icon-btn hide-sm" + (showMini ? " on" : "")} title="نقشه کوچک" onClick={() => setShowMini((v) => !v)}>
          <Icon name="map" size={16} />
        </button>
      </div>

      {!props.mobile && showMini && mini && (
        <div className="canvas-minimap" dir="rtl" onPointerDown={(e) => e.stopPropagation()}>
          <div className="minimap-title">
            <span>نمای کلی</span>
            <span>{Math.round(view.k * 100)}%</span>
          </div>
          <svg
            viewBox={`${mini.minX} ${mini.minY} ${mini.w} ${mini.h}`}
            preserveAspectRatio="xMidYMid meet"
            onClick={(e) => {
              const svg = e.currentTarget;
              const rect = svg.getBoundingClientRect();
              // Map click to minimap coordinate space (preserveAspectRatio meet)
              const scale = Math.min(rect.width / mini.w, rect.height / mini.h);
              const offX = (rect.width - mini.w * scale) / 2;
              const offY = (rect.height - mini.h * scale) / 2;
              const wx = mini.minX + (e.clientX - rect.left - offX) / scale;
              const wy = mini.minY + (e.clientY - rect.top - offY) / scale;
              setView({ k: view.k, x: size.w / 2 - wx * view.k, y: size.h / 2 - wy * view.k });
            }}
          >
            {workflow.edges.map((edge) => {
              const src = nodeById.get(edge.source);
              const tgt = nodeById.get(edge.target);
              const sSpec = src ? specs.get(src.type) : null;
              const tSpec = tgt ? specs.get(tgt.type) : null;
              if (!src || !tgt || !sSpec || !tSpec) return null;
              const sp = portPoint(src, sSpec, edge.sourceHandle, "out");
              const tp = portPoint(tgt, tSpec, edge.targetHandle || "exec", "in");
              return (
                <line
                  key={edge.id}
                  x1={sp.x}
                  y1={sp.y}
                  x2={tp.x}
                  y2={tp.y}
                  stroke={edge.kind === "data" ? EDGE_COLORS.data : edge.kind === "conditional" ? EDGE_COLORS.conditional : EDGE_COLORS.exec}
                  strokeWidth={5}
                  opacity={0.5}
                />
              );
            })}
            {workflow.nodes.map((n) => {
              const spec = specs.get(n.type);
              const rows = spec ? getRightPorts(spec, false) : [];
              const summary = spec ? nodeSummary(n, spec) : null;
              const h = spec ? nodeHeight(spec, rows, summary ? SUMMARY_H : 0) : 110;
              return <rect key={n.id} x={n.pos.x} y={n.pos.y} width={NODE_W} height={h} rx={16} fill={selected.has(n.id) ? "var(--accent)" : "var(--muted)"} opacity={selected.has(n.id) ? 0.95 : 0.55} />;
            })}
            <rect x={mini.vx} y={mini.vy} width={mini.vw} height={mini.vh} rx={12} fill="var(--accent)" opacity={0.12} stroke="var(--accent2)" strokeWidth={7} />
          </svg>
        </div>
      )}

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

      {ctxMenu && (
        <>
          <div className="popover-backdrop" style={{ zIndex: 94 }} onPointerDown={() => setCtxMenu(null)} />
          <div className="ctx-menu" style={{ left: ctxMenu.x, top: ctxMenu.y, position: "fixed" }} onPointerDown={(e) => e.stopPropagation()}>
            <button
              className="ctx-item"
              onClick={() => {
                setQuickAdd(ctxMenu.id);
                if (props.onSelectNodes) props.onSelectNodes([ctxMenu.id]);
                setCtxMenu(null);
              }}
            >
              <Icon name="plus" size={14} /> افزودن بلوک بعدی
            </button>
            <button
              className="ctx-item"
              onClick={() => {
                const id = ctxMenu.id;
                setCtxMenu(null);
                props.onNodeAction?.("duplicate", id);
              }}
            >
              <Icon name="copy" size={14} /> کپی بلوک
            </button>
            <div className="ctx-sep" />
            <button
              className="ctx-item danger"
              onClick={() => {
                const id = ctxMenu.id;
                setCtxMenu(null);
                props.onNodeAction?.("delete", id);
              }}
            >
              <Icon name="trash" size={14} /> حذف بلوک
            </button>
          </div>
        </>
      )}
    </div>
  );
}
