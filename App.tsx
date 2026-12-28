import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, initTelegram } from "./api";
import Canvas, { NODE_W } from "./Canvas";
import Copilot from "./Copilot";
import DataStudio from "./DataStudio";
import Inspector from "./Inspector";
import Library from "./Library";
import Toolbar from "./Toolbar";
import { BottomPanel, DiagnosticsPanel, LogsPanel, MoreSheet, SimulatorPanel, VersionsPanel } from "./Panels";
import { LiveTestModal, ProjectsModal, PublishModal, SubflowsModal } from "./modals";
import { Icon } from "./icons";
import type {
  BottomTab,
  Catalog,
  EditorMode,
  Issue,
  Me,
  Project,
  ProjectBrief,
  SideTab,
  SimEventPayload,
  SimResult,
  Subflow,
  TemplateInfo,
  Validation,
  WFEdge,
  Workflow,
  WFNode,
} from "./types";

function uid(prefix: string) {
  return prefix + Math.random().toString(16).slice(2, 8);
}

function clone<T>(v: T): T {
  return JSON.parse(JSON.stringify(v)) as T;
}

function isTypingTarget(t: EventTarget | null): boolean {
  const el = t as HTMLElement | null;
  if (!el || !el.tagName) return false;
  const tag = el.tagName.toUpperCase();
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el.isContentEditable;
}

function useIsMobile() {
  const [mobile, setMobile] = useState(() => (typeof window !== "undefined" ? window.innerWidth <= 1080 : false));
  useEffect(() => {
    const mq = window.matchMedia("(max-width: 1080px)");
    const onChange = () => setMobile(mq.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);
  return mobile;
}

export default function App() {
  const isMobile = useIsMobile();

  // ---------- Boot / catalog ----------
  const [me, setMe] = useState<Me | null>(null);
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [templates, setTemplates] = useState<TemplateInfo[]>([]);
  const [projects, setProjects] = useState<ProjectBrief[]>([]);
  const [bootError, setBootError] = useState<string | null>(null);
  const [booting, setBooting] = useState(true);

  // ---------- Project / workflow ----------
  const [project, setProject] = useState<Project | null>(null);
  const [workflow, setWorkflow] = useState<Workflow | null>(null);
  const workflowRef = useRef<Workflow | null>(null);
  workflowRef.current = workflow;
  const projectRef = useRef<Project | null>(null);
  projectRef.current = project;

  // ---------- Editor UI state ----------
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const selectedRef = useRef(selected);
  selectedRef.current = selected;
  const [selectedEdge, setSelectedEdge] = useState<string | null>(null);
  const selectedEdgeRef = useRef(selectedEdge);
  selectedEdgeRef.current = selectedEdge;

  const [mode, setMode] = useState<EditorMode>(() => {
    try {
      return (window.localStorage.getItem("tbs_mode") as EditorMode) || "simple";
    } catch {
      return "simple";
    }
  });
  useEffect(() => {
    try {
      window.localStorage.setItem("tbs_mode", mode);
    } catch {
      /* ignore */
    }
  }, [mode]);

  const [theme, setTheme] = useState<"dark" | "light">(() => {
    try {
      return (window.localStorage.getItem("tbs_theme") as "dark" | "light") || "dark";
    } catch {
      return "dark";
    }
  });
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      window.localStorage.setItem("tbs_theme", theme);
    } catch {
      /* ignore */
    }
    try {
      const w = window.Telegram?.WebApp;
      const bg = theme === "dark" ? "#0e1420" : "#ffffff";
      if (w?.setHeaderColor) w.setHeaderColor(bg);
      if (w?.setBackgroundColor) w.setBackgroundColor(bg);
    } catch {
      /* ignore */
    }
  }, [theme]);

  const [recentTypes, setRecentTypes] = useState<string[]>(() => {
    try {
      const raw = JSON.parse(window.localStorage.getItem("tbs_recent") || "[]");
      return Array.isArray(raw) ? raw.filter((x: any) => typeof x === "string") : [];
    } catch {
      return [];
    }
  });
  const rememberRecent = useCallback((type: string) => {
    setRecentTypes((cur) => {
      const next = [type, ...cur.filter((t) => t !== type)].slice(0, 6);
      try {
        window.localStorage.setItem("tbs_recent", JSON.stringify(next));
      } catch {
        /* ignore */
      }
      return next;
    });
  }, []);

  const [libraryOpen, setLibraryOpen] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sideTab, setSideTab] = useState<SideTab>("inspector");
  const sideTabRef = useRef(sideTab);
  sideTabRef.current = sideTab;
  const [bottomOpen, setBottomOpen] = useState(false);
  const [bottomTab, setBottomTab] = useState<BottomTab>("simulator");
  const bottomRef = useRef({ open: bottomOpen, tab: bottomTab });
  bottomRef.current = { open: bottomOpen, tab: bottomTab };

  const [validation, setValidation] = useState<Validation | null>(null);
  const [fitKey, setFitKey] = useState("0");
  const viewCenter = useRef({ x: 400, y: 250 });
  const addCount = useRef(0);

  const [saveStatus, setSaveStatus] = useState<"saved" | "saving" | "dirty" | "error">("saved");
  const [saveError, setSaveError] = useState("");
  const saveTimer = useRef<number | null>(null);
  const validateTimer = useRef<number | null>(null);
  const validateSeq = useRef(0);
  const saveSeq = useRef(0);

  const [toast, setToast] = useState<{ msg: string; kind: "ok" | "err" } | null>(null);
  const toastTimer = useRef<number | null>(null);

  const [simResult, setSimResult] = useState<SimResult | null>(null);
  const [simRunning, setSimRunning] = useState(false);
  const [simError, setSimError] = useState<string | null>(null);

  const [moreOpen, setMoreOpen] = useState(false);
  const [modal, setModal] = useState<"projects" | "publish" | "live" | "subflows" | null>(null);
  const modalRef = useRef(modal);
  modalRef.current = modal;

  const [tablesVersion, setTablesVersion] = useState(0);
  const [versionsRefresh, setVersionsRefresh] = useState(0);
  const [logsRefresh, setLogsRefresh] = useState(0);

  // ---------- History (undo/redo) ----------
  const historyRef = useRef<{ past: Workflow[]; future: Workflow[] }>({ past: [], future: [] });
  const [histVersion, setHistVersion] = useState(0);

  const notify = useCallback((msg: string, kind: "ok" | "err" = "ok") => {
    setToast({ msg, kind });
    if (toastTimer.current) window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(null), kind === "err" ? 4500 : 2800);
  }, []);

  // ---------- Save / validate ----------
  const validateNow = useCallback((wf: Workflow) => {
    const pid = projectRef.current?.id;
    if (!pid) return;
    if (validateTimer.current) window.clearTimeout(validateTimer.current);
    validateTimer.current = window.setTimeout(async () => {
      const seq = ++validateSeq.current;
      try {
        const v = await api.validate(pid, wf);
        if (seq === validateSeq.current && projectRef.current?.id === pid) setValidation(v);
      } catch {
        /* ignore validation network errors */
      }
    }, 450);
  }, []);

  const saveNow = useCallback(async (wf?: Workflow | null, silent = false): Promise<boolean> => {
    const p = projectRef.current;
    const w = wf || workflowRef.current;
    if (!p || !w) return true;
    if (saveTimer.current) {
      window.clearTimeout(saveTimer.current);
      saveTimer.current = null;
    }
    const seq = ++saveSeq.current;
    if (!silent) setSaveStatus("saving");
    try {
      const res = await api.saveProject(p.id, { name: p.name, description: p.description, workflow: w });
      if (seq === saveSeq.current && projectRef.current?.id === p.id) {
        setSaveStatus("saved");
        setSaveError("");
        if (res.project.validation) setValidation(res.project.validation);
        setProjects((cur) => cur.map((x) => (x.id === p.id ? { ...x, name: res.project.name, updated_at: res.project.updated_at, nodes: res.project.workflow.nodes.length } : x)));
      }
      return true;
    } catch (e: any) {
      setSaveStatus("error");
      setSaveError(e.message || "ذخیره ناموفق بود");
      if (!silent) notify(e.message || "ذخیره ناموفق بود", "err");
      return false;
    }
  }, [notify]);

  const scheduleSave = useCallback(
    (wf: Workflow) => {
      setSaveStatus("dirty");
      if (saveTimer.current) window.clearTimeout(saveTimer.current);
      saveTimer.current = window.setTimeout(() => {
        saveNow(wf);
      }, 650);
    },
    [saveNow]
  );

  const setWorkflowLive = useCallback(
    (next: Workflow) => {
      setWorkflow(next);
      workflowRef.current = next;
      scheduleSave(next);
      validateNow(next);
    },
    [scheduleSave, validateNow]
  );

  const pushHistory = useCallback(() => {
    const cur = workflowRef.current;
    if (!cur) return;
    const h = historyRef.current;
    h.past.push(clone(cur));
    if (h.past.length > 60) h.past.shift();
    h.future = [];
    setHistVersion((v) => v + 1);
  }, []);

  const commitWorkflow = useCallback(
    (next: Workflow) => {
      pushHistory();
      setWorkflowLive(next);
    },
    [pushHistory, setWorkflowLive]
  );

  const undo = useCallback(() => {
    const h = historyRef.current;
    const cur = workflowRef.current;
    if (!cur || h.past.length === 0) return;
    h.future.push(clone(cur));
    const prev = h.past.pop()!;
    setWorkflowLive(prev);
    setHistVersion((v) => v + 1);
  }, [setWorkflowLive]);

  const redo = useCallback(() => {
    const h = historyRef.current;
    const cur = workflowRef.current;
    if (!cur || h.future.length === 0) return;
    h.past.push(clone(cur));
    const next = h.future.pop()!;
    setWorkflowLive(next);
    setHistVersion((v) => v + 1);
  }, [setWorkflowLive]);

  // ---------- Project loading ----------
  const applyProject = useCallback(
    (p: Project, bumpTables = true) => {
      setProject(p);
      projectRef.current = p;
      setWorkflow(p.workflow);
      workflowRef.current = p.workflow;
      setValidation(p.validation || null);
      setSelected(new Set());
      setSelectedEdge(null);
      historyRef.current = { past: [], future: [] };
      setHistVersion((v) => v + 1);
      setSimResult(null);
      setSimError(null);
      setSaveStatus("saved");
      setSaveError("");
      setFitKey(String(Date.now()));
      setModal(null);
      if (bumpTables) setTablesVersion((v) => v + 1);
      try {
        window.localStorage.setItem("tbs_last_project", p.id);
      } catch {
        /* ignore */
      }
    },
    []
  );

  const refreshProject = useCallback(async (applyWorkflowFromServer = false) => {
    const pid = projectRef.current?.id;
    if (!pid) return;
    try {
      const r = await api.getProject(pid);
      if (projectRef.current?.id !== pid) return;
      setProject(r.project);
      projectRef.current = r.project;
      if (r.project.validation) setValidation(r.project.validation);
      if (applyWorkflowFromServer) {
        setWorkflow(r.project.workflow);
        workflowRef.current = r.project.workflow;
      }
    } catch {
      /* ignore */
    }
  }, []);

  const openProject = useCallback(
    async (id: string) => {
      try {
        if (projectRef.current && projectRef.current.id !== id) {
          await saveNow(workflowRef.current, true);
        }
        const r = await api.getProject(id);
        applyProject(r.project);
      } catch (e: any) {
        notify(e.message || "باز کردن پروژه ناموفق بود", "err");
      }
    },
    [applyProject, notify, saveNow]
  );

  const reloadProjects = useCallback(async (): Promise<ProjectBrief[]> => {
    try {
      const r = await api.listProjects();
      setProjects(r.projects);
      return r.projects;
    } catch {
      return [];
    }
  }, []);

  const boot = useCallback(async () => {
    setBooting(true);
    setBootError(null);
    try {
      initTelegram();
      const [meRes, catRes, tplRes, projRes] = await Promise.all([
        api.me(),
        api.catalog(),
        api.templates(),
        api.listProjects(),
      ]);
      setMe(meRes);
      setCatalog(catRes);
      setTemplates(tplRes.templates);
      let list = projRes.projects;
      setProjects(list);
      if (list.length === 0) {
        const created = await api.createProject({ name: "اولین ربات من", template_id: "welcome" });
        list = await reloadProjects();
        if (list.length === 0) list = [{ id: created.project.id, name: created.project.name, description: "", nodes: 0, updated_at: created.project.updated_at, created_at: created.project.created_at }];
        applyProject(created.project);
      } else {
        let last = "";
        try {
          last = window.localStorage.getItem("tbs_last_project") || "";
        } catch {
          /* ignore */
        }
        const target = list.find((p) => p.id === last) || list[0];
        const r = await api.getProject(target.id);
        applyProject(r.project);
      }
    } catch (e: any) {
      setBootError(e.message || "خطا در بارگذاری استودیو");
    } finally {
      setBooting(false);
    }
  }, [applyProject, reloadProjects]);

  useEffect(() => {
    boot();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // warn on tab close when unsaved
  useEffect(() => {
    const handler = (e: BeforeUnloadEvent) => {
      if (saveStatus === "dirty" || saveStatus === "saving" || saveStatus === "error") {
        e.preventDefault();
        e.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [saveStatus]);

  const specs = useMemo(() => new Map((catalog?.nodes || []).map((n) => [n.type, n])), [catalog]);
  const simCommands = useMemo(() => {
    const out: string[] = [];
    const seen = new Set<string>();
    (workflow?.nodes || []).forEach((n) => {
      if (n.type !== "command") return;
      const cmd = String((n.config || {}).command || "").trim().replace(/^\//, "").toLowerCase();
      if (!cmd || cmd === "start" || seen.has(cmd)) return;
      seen.add(cmd);
      out.push(cmd);
    });
    return out;
  }, [workflow?.nodes]);
  const selectedNodes = useMemo(() => (workflow ? workflow.nodes.filter((n) => selected.has(n.id)) : []), [workflow, selected]);
  const singleNode = selectedNodes.length === 1 ? selectedNodes[0] : null;
  const singleSpec = singleNode ? specs.get(singleNode.type) || null : null;

  const allIssues = useMemo<Issue[]>(() => {
    if (!validation) return [];
    return [...validation.errors, ...validation.warnings];
  }, [validation]);
  const nodeIssues = useMemo(
    () => (singleNode ? allIssues.filter((i) => i.node_id === singleNode.id) : []),
    [allIssues, singleNode]
  );

  // ---------- Node / edge operations ----------
  const addNode = useCallback(
    (type: string, pos?: { x: number; y: number }) => {
      const wf = workflowRef.current;
      if (!wf) return;
      const spec = specs.get(type);
      if (!spec) return;
      const cfg: Record<string, any> = {};
      spec.fields.forEach((f) => {
        cfg[f.key] = f.default === undefined ? null : clone(f.default);
      });
      if (type === "webhook_trigger") cfg.secret = uid("whsec");
      const offset = (addCount.current++ % 6) * 26;
      const p = pos || { x: Math.round(viewCenter.current.x - 118 + offset), y: Math.round(viewCenter.current.y - 40 + offset) };
      const id = uid("n");
      const node: WFNode = { id, type, title: spec.title, pos: { x: Math.round(p.x), y: Math.round(p.y) }, config: cfg };
      const next: Workflow = { ...wf, nodes: [...wf.nodes, node] };
      rememberRecent(type);
      commitWorkflow(next);
      setSelected(new Set([id]));
      setSelectedEdge(null);
      setSideTab("inspector");
      if (isMobile) {
        setLibraryOpen(false);
        setSidebarOpen(true);
        setBottomOpen(false);
        setMoreOpen(false);
      }
      return id;
    },
    [specs, commitWorkflow, isMobile, rememberRecent]
  );

  const onDropAdd = useCallback(
    (type: string, pos: { x: number; y: number }) => {
      addNode(type, pos);
    },
    [addNode]
  );

  const updateSelectedNode = useCallback(
    (patch: { title?: string; config?: Record<string, any>; policy?: any; group?: string }) => {
      const wf = workflowRef.current;
      if (!wf || selectedRef.current.size !== 1) return;
      const id = [...selectedRef.current][0];
      const nodes = wf.nodes.map((n) => {
        if (n.id !== id) return n;
        const next: WFNode = { ...n };
        if (patch.title !== undefined) next.title = patch.title;
        if (patch.config) next.config = { ...n.config, ...patch.config };
        if (patch.policy !== undefined) {
          if (patch.policy) next.policy = patch.policy;
          else delete next.policy;
        }
        if (patch.group !== undefined) {
          if (patch.group) next.group = patch.group;
          else delete next.group;
        }
        return next;
      });
      commitWorkflow({ ...wf, nodes });
    },
    [commitWorkflow]
  );

  const moveNodes = useCallback(
    (moves: { id: string; x: number; y: number }[]) => {
      const wf = workflowRef.current;
      if (!wf) return;
      const map = new Map(moves.map((m) => [m.id, m]));
      const nodes = wf.nodes.map((n) => {
        const m = map.get(n.id);
        return m ? { ...n, pos: { x: Math.round(m.x), y: Math.round(m.y) } } : n;
      });
      setWorkflowLive({ ...wf, nodes });
    },
    [setWorkflowLive]
  );

  const addEdge = useCallback(
    (source: string, sourceHandle: string, target: string, targetHandle: string) => {
      const wf = workflowRef.current;
      if (!wf) return;
      const src = wf.nodes.find((n) => n.id === source);
      const tgt = wf.nodes.find((n) => n.id === target);
      if (!src || !tgt) return;
      const srcSpec = specs.get(src.type);
      const tgtSpec = specs.get(tgt.type);
      if (!srcSpec || !tgtSpec) return;
      if (source === target) {
        notify("اتصال یک بلوک به خودش مجاز نیست.", "err");
        return;
      }
      const outPort = srcSpec.outputs.find((p) => p.key === sourceHandle && p.kind === "data");
      if (outPort) {
        const inPort = tgtSpec.inputs.find((i) => i.key === targetHandle);
        if (!inPort) {
          notify("این بلوک ورودی داده‌ای با این نام ندارد.", "err");
          return;
        }
        const duplicate = wf.edges.some(
          (e) => e.kind === "data" && e.source === source && e.sourceHandle === sourceHandle && e.target === target && e.targetHandle === targetHandle
        );
        if (duplicate) {
          notify("این اتصال داده از قبل وجود دارد.", "err");
          return;
        }
        const edge: WFEdge = { id: uid("e"), source, sourceHandle, target, targetHandle, kind: "data" };
        commitWorkflow({ ...wf, edges: [...wf.edges, edge] });
        return;
      }
      // exec / conditional
      if (tgtSpec.entry) {
        notify("به بلوک شروع‌کننده نمی‌توان اتصال اجرا داد.", "err");
        return;
      }
      const dupExec = wf.edges.some((e) => e.kind !== "data" && e.source === source && e.sourceHandle === sourceHandle);
      if (dupExec) {
        notify("از این خروجی قبلاً یک اتصال کشیده شده است. ابتدا آن را حذف کنید.", "err");
        return;
      }
      const hasBranchPort = srcSpec.outputs.some((p) => p.kind === "branch" && p.key === sourceHandle);
      const kind: WFEdge["kind"] = hasBranchPort && sourceHandle !== "exec" ? "conditional" : "exec";
      const edge: WFEdge = { id: uid("e"), source, sourceHandle, target, targetHandle: "exec", kind };
      commitWorkflow({ ...wf, edges: [...wf.edges, edge] });
    },
    [specs, commitWorkflow, notify]
  );

  const deleteSelection = useCallback(() => {
    const wf = workflowRef.current;
    if (!wf) return;
    const ids = new Set(selectedRef.current);
    const edgeId = selectedEdgeRef.current;
    if (ids.size === 0 && !edgeId) return;
    const nodes = wf.nodes.filter((n) => !ids.has(n.id));
    const edges = wf.edges.filter((e) => e.id !== edgeId && !ids.has(e.source) && !ids.has(e.target));
    commitWorkflow({ ...wf, nodes, edges });
    setSelected(new Set());
    setSelectedEdge(null);
  }, [commitWorkflow]);

  const duplicateSelection = useCallback(() => {
    const wf = workflowRef.current;
    if (!wf) return;
    const ids = new Set(selectedRef.current);
    if (ids.size === 0) return;
    const map = new Map<string, string>();
    const copies: WFNode[] = [];
    wf.nodes.forEach((n) => {
      if (!ids.has(n.id)) return;
      const nid = uid("n");
      map.set(n.id, nid);
      copies.push({ ...clone(n), id: nid, pos: { x: n.pos.x + 36, y: n.pos.y + 36 } });
    });
    const edgesCopy: WFEdge[] = [];
    wf.edges.forEach((e) => {
      if (map.has(e.source) && map.has(e.target)) {
        edgesCopy.push({ ...e, id: uid("e"), source: map.get(e.source)!, target: map.get(e.target)! });
      }
    });
    const next: Workflow = { ...wf, nodes: [...wf.nodes, ...copies], edges: [...wf.edges, ...edgesCopy] };
    commitWorkflow(next);
    setSelected(new Set(copies.map((c) => c.id)));
    setSelectedEdge(null);
    notify(copies.length === 1 ? "بلوک کپی شد." : `${copies.length} بلوک کپی شد.`);
  }, [commitWorkflow, notify]);

  const addNodeWithConnection = useCallback(
    (type: string, afterId: string, handle: string) => {
      const wf = workflowRef.current;
      if (!wf) return;
      const spec = specs.get(type);
      const after = wf.nodes.find((n) => n.id === afterId);
      if (!spec || !after) return;
      if (spec.entry) {
        notify("بلوک شروع‌کننده را نمی‌توان به بلوک دیگری متصل کرد.", "err");
        return;
      }
      const cfg: Record<string, any> = {};
      spec.fields.forEach((f) => {
        cfg[f.key] = f.default === undefined ? null : clone(f.default);
      });
      if (type === "webhook_trigger") cfg.secret = uid("whsec");
      // Find a free spot to the right of the source block.
      let y = Math.round(after.pos.y);
      for (let i = 0; i < 12; i++) {
        const clash = wf.nodes.some((n) => Math.abs(n.pos.x - (after.pos.x + NODE_W + 96)) < 60 && Math.abs(n.pos.y - y) < 70);
        if (!clash) break;
        y += 96;
      }
      const id = uid("n");
      const node: WFNode = { id, type, title: spec.title, pos: { x: Math.round(after.pos.x + NODE_W + 96), y }, config: cfg };
      const afterSpec = specs.get(after.type);
      const dupExec = wf.edges.some((e) => e.kind !== "data" && e.source === afterId && (e.sourceHandle || "exec") === handle);
      let edges = wf.edges;
      if (!dupExec) {
        const hasBranchPort = afterSpec ? afterSpec.outputs.some((p) => p.kind === "branch" && p.key === handle) : false;
        const kind: WFEdge["kind"] = hasBranchPort && handle !== "exec" ? "conditional" : "exec";
        edges = [...edges, { id: uid("e"), source: afterId, sourceHandle: handle, target: id, targetHandle: "exec", kind }];
      }
      rememberRecent(type);
      commitWorkflow({ ...wf, nodes: [...wf.nodes, node], edges });
      setSelected(new Set([id]));
      setSelectedEdge(null);
      setSideTab("inspector");
      if (isMobile) {
        setLibraryOpen(false);
        setSidebarOpen(true);
        setBottomOpen(false);
      }
      if (dupExec) notify("این خروجی اتصال داشت؛ بلوک بدون اتصال اضافه شد.");
    },
    [specs, commitWorkflow, notify, rememberRecent, isMobile]
  );

  const duplicateNodeById = useCallback(
    (id: string) => {
      const wf = workflowRef.current;
      if (!wf) return;
      const src = wf.nodes.find((n) => n.id === id);
      if (!src) return;
      const nid = uid("n");
      const copy: WFNode = { ...clone(src), id: nid, pos: { x: src.pos.x + 40, y: src.pos.y + 40 } };
      commitWorkflow({ ...wf, nodes: [...wf.nodes, copy] });
      setSelected(new Set([nid]));
      setSelectedEdge(null);
      setSideTab("inspector");
      notify("بلوک کپی شد.");
    },
    [commitWorkflow, notify]
  );

  const deleteNodeById = useCallback(
    (id: string) => {
      const wf = workflowRef.current;
      if (!wf) return;
      const nodes = wf.nodes.filter((n) => n.id !== id);
      const edges = wf.edges.filter((e) => e.source !== id && e.target !== id);
      commitWorkflow({ ...wf, nodes, edges });
      setSelected((cur) => {
        const next = new Set(cur);
        next.delete(id);
        return next;
      });
      setSelectedEdge((cur) => (cur && !edges.some((e) => e.id === cur) ? null : cur));
    },
    [commitWorkflow]
  );

  const autoSaveAnswer = useCallback(
    (nodeId: string, varName: string) => {
      const wf = workflowRef.current;
      if (!wf) return;
      const src = wf.nodes.find((n) => n.id === nodeId);
      if (!src) return;
      const portMap: Record<string, string> = {
        input_text: "text",
        wait_input: "text",
        input_number: "value",
        input_file: "file_id",
        form: "data",
        confirmation: "confirmed",
        selection: "value",
      };
      const port = portMap[src.type];
      const setSpec = specs.get("set_variable");
      if (!port || !setSpec) return;
      const var_defs = wf.var_defs || [];
      const exists = var_defs.some((v) => v.name === varName);
      const sid = uid("n");
      const cfg: Record<string, any> = {};
      setSpec.fields.forEach((f) => {
        cfg[f.key] = f.default === undefined ? null : clone(f.default);
      });
      cfg.name = varName;
      cfg.scope = "user";
      cfg.value = `{{out.${nodeId}.${port}}}`;
      const setNode: WFNode = {
        id: sid,
        type: "set_variable",
        title: `ذخیره در ${varName}`,
        pos: { x: Math.round(src.pos.x + NODE_W + 96), y: Math.round(src.pos.y) },
        config: cfg,
      };
      const existing = wf.edges.find((e) => e.kind !== "data" && e.source === nodeId && (e.sourceHandle || "exec") === "exec");
      let edges = wf.edges;
      if (existing) {
        // Insert the save block into the existing chain so nothing is lost.
        edges = edges.map((e) => (e.id === existing.id ? { ...e, source: sid, sourceHandle: "exec" } : e));
      }
      edges = [...edges, { id: uid("e"), source: nodeId, sourceHandle: "exec", target: sid, targetHandle: "exec", kind: "exec" }];
      const nextVar = exists
        ? var_defs
        : [...var_defs, { name: varName, type: port === "confirmed" ? "boolean" : port === "data" ? "object" : "text", scope: "user", default: "" }];
      commitWorkflow({ ...wf, nodes: [...wf.nodes, setNode], edges, var_defs: nextVar });
      notify(`پاسخ به‌صورت خودکار در متغیر «${varName}» ذخیره می‌شود.`);
    },
    [specs, commitWorkflow, notify]
  );

  const quickStart = useCallback(() => {
    const wf = workflowRef.current;
    if (!wf) return;
    const existing = wf.nodes.find((n) => n.type === "start");
    if (existing) {
      setSelected(new Set([existing.id]));
      setSelectedEdge(null);
      setSideTab("inspector");
      setSidebarOpen(true);
      notify("بلوک شروع از قبل روی بوم است.");
      return;
    }
    addNode("start");
  }, [addNode, notify]);

  const changeVarDefs = useCallback(
    (defs: any[]) => {
      const wf = workflowRef.current;
      if (!wf) return;
      commitWorkflow({ ...wf, var_defs: defs });
    },
    [commitWorkflow]
  );

  const saveSubflows = useCallback(
    (subs: Subflow[]) => {
      const wf = workflowRef.current;
      if (!wf) return;
      commitWorkflow({ ...wf, subflows: subs });
      setModal(null);
    },
    [commitWorkflow]
  );

  const renameProject = useCallback(
    (name: string) => {
      const p = projectRef.current;
      if (!p) return;
      const next = { ...p, name };
      setProject(next);
      projectRef.current = next;
      setSaveStatus("dirty");
      if (saveTimer.current) window.clearTimeout(saveTimer.current);
      saveTimer.current = window.setTimeout(() => saveNow(workflowRef.current), 650);
    },
    [saveNow]
  );

  const changeDescription = useCallback(
    (description: string) => {
      const p = projectRef.current;
      if (!p) return;
      const next = { ...p, description };
      setProject(next);
      projectRef.current = next;
      setSaveStatus("dirty");
      if (saveTimer.current) window.clearTimeout(saveTimer.current);
      saveTimer.current = window.setTimeout(() => saveNow(workflowRef.current), 650);
    },
    [saveNow]
  );

  // ---------- Simulator ----------
  const runSim = useCallback(
    async (payload: SimEventPayload) => {
      const p = projectRef.current;
      if (!p || simRunning) return;
      setSimRunning(true);
      setSimError(null);
      try {
        const ok = await saveNow(workflowRef.current, true);
        if (!ok) throw new Error(saveError || "ابتدا خطای ذخیره‌سازی را برطرف کنید.");
        const r = await api.simulate(p.id, payload);
        setSimResult(r);
        if (r.diagnostics) setValidation(r.diagnostics);
        setBottomOpen(true);
        setBottomTab("simulator");
        if (isMobile) {
          setLibraryOpen(false);
          setSidebarOpen(false);
          setMoreOpen(false);
        }
        setLogsRefresh((v) => v + 1);
      } catch (e: any) {
        setSimError(e.message || "اجرای شبیه‌سازی ناموفق بود");
      } finally {
        setSimRunning(false);
      }
    },
    [simRunning, saveNow, saveError, isMobile]
  );

  const resumeSim = useCallback(
    async (payload: Record<string, any>) => {
      const p = projectRef.current;
      if (!p || simRunning) return;
      setSimRunning(true);
      setSimError(null);
      try {
        const r = await api.resumeSim(p.id, payload);
        setSimResult(r);
        if (r.diagnostics) setValidation(r.diagnostics);
        setLogsRefresh((v) => v + 1);
      } catch (e: any) {
        setSimError(e.message || "ادامه شبیه‌سازی ناموفق بود");
      } finally {
        setSimRunning(false);
      }
    },
    [simRunning]
  );

  const resetSim = useCallback(async () => {
    const p = projectRef.current;
    if (!p) return;
    try {
      await api.resetSim(p.id);
    } catch {
      /* ignore */
    }
    setSimResult(null);
    setSimError(null);
  }, []);

  const openBottom = useCallback(
    (tab: BottomTab) => {
      setBottomTab(tab);
      setBottomOpen(true);
      if (isMobile) {
        setLibraryOpen(false);
        setSidebarOpen(false);
        setMoreOpen(false);
      }
      if (tab === "logs") setLogsRefresh((v) => v + 1);
      if (tab === "versions") setVersionsRefresh((v) => v + 1);
    },
    [isMobile]
  );

  const selectNodeFromIssue = useCallback(
    (id: string) => {
      const wf = workflowRef.current;
      if (!wf || !wf.nodes.some((n) => n.id === id)) return;
      setSelected(new Set([id]));
      setSelectedEdge(null);
      setSideTab("inspector");
      setSidebarOpen(true);
      if (isMobile) {
        setBottomOpen(false);
        setLibraryOpen(false);
        setMoreOpen(false);
      }
    },
    [isMobile]
  );

  const applyCopilotWorkflow = useCallback(
    (wf: Workflow, message: string) => {
      commitWorkflow(wf);
      setSelected(new Set());
      setSelectedEdge(null);
      setTablesVersion((v) => v + 1);
      setFitKey(String(Date.now()));
      notify(message || "تغییرات Copilot اعمال شد.", "ok");
    },
    [commitWorkflow, notify]
  );

  const onTablesChanged = useCallback(async () => {
    await refreshProject(true);
    setTablesVersion((v) => v + 1);
    const wf = workflowRef.current;
    if (wf) validateNow(wf);
  }, [refreshProject, validateNow]);

  const openPublish = useCallback(async () => {
    if (saveTimer.current) {
      const ok = await saveNow(workflowRef.current);
      if (!ok) return;
    } else if (saveStatus === "error") {
      const ok = await saveNow(workflowRef.current);
      if (!ok) return;
    }
    setModal("publish");
  }, [saveNow, saveStatus]);

  const openLiveTest = useCallback(async () => {
    const ok = await saveNow(workflowRef.current);
    if (!ok) return;
    setModal("live");
  }, [saveNow]);

  const [projectsTab, setProjectsTab] = useState<"projects" | "new">("projects");
  const openProjects = useCallback(
    async (tab: "projects" | "new" = "projects") => {
      await saveNow(workflowRef.current, true);
      await reloadProjects();
      setProjectsTab(tab);
      setModal("projects");
    },
    [saveNow, reloadProjects]
  );

  const rollbackFromPanel = useCallback(
    async (no: number) => {
      const p = projectRef.current;
      if (!p) return;
      await api.rollback(p.id, no);
      notify(`ربات به نسخه ${no} برگشت.`, "ok");
      await refreshProject(false);
      setVersionsRefresh((v) => v + 1);
    },
    [notify, refreshProject]
  );

  const onProjectDeleted = useCallback(
    async (id: string) => {
      const list = await reloadProjects();
      if (projectRef.current?.id === id) {
        projectRef.current = null;
        if (list.length > 0) await openProject(list[0].id);
        else {
          try {
            const created = await api.createProject({ name: "اولین ربات من", template_id: "welcome" });
            await reloadProjects();
            applyProject(created.project);
          } catch (e: any) {
            notify(e.message || "ساخت پروژه ناموفق بود", "err");
          }
        }
      }
    },
    [reloadProjects, openProject, applyProject, notify]
  );

  const onProjectCreated = useCallback(
    async (p: Project) => {
      await reloadProjects();
      await saveNow(undefined, true);
      applyProject(p);
    },
    [reloadProjects, saveNow, applyProject]
  );

  // ---------- Keyboard shortcuts ----------
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (modalRef.current) {
        if (e.key === "Escape") setModal(null);
        return;
      }
      if (isTypingTarget(e.target)) return;
      const mod = e.ctrlKey || e.metaKey;
      if (mod && e.key.toLowerCase() === "z") {
        e.preventDefault();
        if (e.shiftKey) redo();
        else undo();
      } else if (mod && e.key.toLowerCase() === "y") {
        e.preventDefault();
        redo();
      } else if (mod && e.key.toLowerCase() === "d") {
        e.preventDefault();
        duplicateSelection();
      } else if (mod && e.key.toLowerCase() === "s") {
        e.preventDefault();
        saveNow(workflowRef.current);
      } else if (e.key === "Delete" || e.key === "Backspace") {
        if (selectedRef.current.size > 0 || selectedEdgeRef.current) {
          e.preventDefault();
          deleteSelection();
        }
      } else if (e.key === "Escape") {
        if (selectedRef.current.size > 0 || selectedEdgeRef.current) {
          setSelected(new Set());
          setSelectedEdge(null);
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  // ---------- Render: boot states ----------
  if (booting) {
    return (
      <div className="boot-screen">
        <div className="boot-card">
          <div className="boot-logo">
            <Icon name="bot" size={30} />
          </div>
          <h1>RoboBuf Bot Studio</h1>
          <p>در حال بارگذاری استودیو...</p>
          <div className="boot-bar">
            <span />
          </div>
        </div>
      </div>
    );
  }

  if (bootError || !me || !catalog || !project || !workflow) {
    return (
      <div className="boot-screen">
        <div className="boot-card">
          <div className="boot-logo err">
            <Icon name="alert-triangle" size={28} />
          </div>
          <h1>بارگذاری استودیو ناموفق بود</h1>
          <p className="boot-err">{bootError || "اطلاعات پروژه در دسترس نیست."}</p>
          <button className="btn primary" onClick={boot}>
            <Icon name="refresh-cw" size={15} /> تلاش دوباره
          </button>
        </div>
      </div>
    );
  }

  const errorsCount = validation?.summary.errors ?? validation?.errors.length ?? 0;
  const warningsCount = validation?.summary.warnings ?? validation?.warnings.length ?? 0;
  const botActive = !!(project.bot?.connected && (project.bot.active_version || 0) > 0);
  const visited = simResult?.visited || [];
  const failedNode = simResult?.status === "failed" && visited.length > 0 ? visited[visited.length - 1] : null;
  const canUndo = historyRef.current.past.length > 0;
  const canRedo = historyRef.current.future.length > 0;
  void histVersion;

  const anySheet = isMobile && (libraryOpen || sidebarOpen || bottomOpen || moreOpen);
  const closeSheets = () => {
    setLibraryOpen(false);
    setSidebarOpen(false);
    setBottomOpen(false);
    setMoreOpen(false);
  };
  const toggleLibrary = () => {
    const next = !libraryOpen;
    setLibraryOpen(next);
    if (next) {
      if (isMobile) {
        setSidebarOpen(false);
        setBottomOpen(false);
      }
      setMoreOpen(false);
    }
  };
  const toggleSidebar = () => {
    const next = !(sidebarOpen && sideTab === "inspector");
    if (next) {
      setSideTab("inspector");
      if (isMobile) {
        setLibraryOpen(false);
        setBottomOpen(false);
      }
      setMoreOpen(false);
    }
    setSidebarOpen(next);
  };
  const openCopilot = () => {
    setSideTab("copilot");
    setSidebarOpen(true);
    if (isMobile) {
      setLibraryOpen(false);
      setBottomOpen(false);
      setMoreOpen(false);
    }
  };
  const openMore = () => {
    const next = !moreOpen;
    if (next) {
      setLibraryOpen(false);
      setSidebarOpen(false);
      setBottomOpen(false);
    }
    setMoreOpen(next);
  };
  const openNodeFromCanvas = (id: string) => {
    setSelected(new Set([id]));
    setSelectedEdge(null);
    setSideTab("inspector");
    setSidebarOpen(true);
    setLibraryOpen(false);
    setBottomOpen(false);
    setMoreOpen(false);
  };

  return (
    <div className={"app" + (isMobile ? " mobile" : "")}>
      <Toolbar
        projectName={project.name}
        onRename={renameProject}
        saveStatus={saveStatus}
        saveError={saveError}
        canUndo={canUndo}
        canRedo={canRedo}
        onUndo={undo}
        onRedo={redo}
        mode={mode}
        onModeChange={setMode}
        libraryOpen={libraryOpen}
        onToggleLibrary={toggleLibrary}
        sidebarOpen={sidebarOpen}
        onToggleSidebar={toggleSidebar}
        onOpenCopilot={openCopilot}
        bottomOpen={bottomOpen}
        activeBottom={bottomTab}
        onOpenBottom={openBottom}
        onLiveTest={openLiveTest}
        onPublish={openPublish}
        onProjects={openProjects}
        errorsCount={errorsCount}
        warningsCount={warningsCount}
        botActive={botActive}
        mobile={isMobile}
        moreOpen={moreOpen}
        onOpenMore={openMore}
        theme={theme}
        onToggleTheme={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
        onSave={() => saveNow(workflowRef.current)}
        onArrange={() => window.dispatchEvent(new Event("studio:arrange"))}
      />

      {anySheet && <div className="sheet-backdrop" onClick={closeSheets} />}

      <div className="workspace">
        <Library catalog={catalog} mode={mode} open={libraryOpen} mobile={isMobile} recent={recentTypes} onClose={() => setLibraryOpen(false)} onAdd={(t) => addNode(t)} />

        <div className="canvas-col">
          <div className="canvas-wrap">
            <Canvas
              workflow={workflow}
              specs={specs}
              categories={catalog.categories}
              mode={mode}
              selected={selected}
              selectedEdgeId={selectedEdge}
              validation={validation}
              runVisited={visited}
              runFailedNode={failedNode}
              fitKey={fitKey}
              mobile={isMobile}
              onNodeTap={isMobile ? openNodeFromCanvas : undefined}
              onQuickAdd={addNodeWithConnection}
              onNodeAction={(action, id) => (action === "duplicate" ? duplicateNodeById(id) : deleteNodeById(id))}
              onQuickStart={quickStart}
              onOpenTemplates={() => openProjects("new")}
              onOpenDiagnostics={() => openBottom("diagnostics")}
              onSelectNodes={(ids, additive) => {
                setSelected((cur) => {
                  if (additive) {
                    const next = new Set(cur);
                    ids.forEach((i) => (next.has(i) ? next.delete(i) : next.add(i)));
                    return next;
                  }
                  return new Set(ids);
                });
              }}
              onSelectEdge={(id) => setSelectedEdge(id)}
              onBeginDrag={pushHistory}
              onMoveNodes={moveNodes}
              onAddEdge={addEdge}
              onDropAdd={onDropAdd}
              onViewCenter={(c) => {
                viewCenter.current = c;
              }}
            />
          </div>

          <button className="lib-fab" onClick={toggleLibrary} title="کتابخانه بلوک‌ها">
            ＋ بلوک‌ها
          </button>

          {isMobile && (
            <button
              className={"canvas-hud" + (errorsCount > 0 ? " err" : warningsCount > 0 ? " warn" : " ok")}
              onClick={() => openBottom("diagnostics")}
              title="وضعیت گردش‌کار — نمایش عیب‌یابی"
            >
              <span className="dot" />
              {errorsCount > 0 ? `${errorsCount} خطا` : warningsCount > 0 ? `${warningsCount} هشدار` : "آماده"}
              <span className="hud-sep">·</span>
              {workflow.nodes.length} بلوک
            </button>
          )}

          <BottomPanel
            open={bottomOpen}
            activeTab={bottomTab}
            errorCount={errorsCount}
            onTabChange={(t) => openBottom(t)}
            onClose={() => setBottomOpen(false)}
          >
            {bottomTab === "simulator" && (
              <SimulatorPanel
                result={simResult}
                running={simRunning}
                error={simError}
                onRun={runSim}
                onResume={resumeSim}
                onReset={resetSim}
                mobile={isMobile}
                commands={simCommands}
              />
            )}
            {bottomTab === "diagnostics" && (
              <DiagnosticsPanel issues={allIssues} errors={errorsCount} warnings={warningsCount} onSelectNode={selectNodeFromIssue} />
            )}
            {bottomTab === "data" && (
              <DataStudio projectId={project.id} tablesVersion={tablesVersion} onTablesChanged={onTablesChanged} />
            )}
            {bottomTab === "versions" && (
              <VersionsPanel projectId={project.id} refreshKey={versionsRefresh} onRollback={rollbackFromPanel} onNotify={notify} />
            )}
            {bottomTab === "logs" && <LogsPanel projectId={project.id} refreshKey={logsRefresh} />}
          </BottomPanel>
        </div>

        {sidebarOpen && (
          <aside className="sidebar">
            <div className="side-tabs">
              <button className={"side-tab" + (sideTab === "inspector" ? " active" : "")} onClick={() => setSideTab("inspector")}>
                <Icon name="sliders" size={15} /> تنظیمات
              </button>
              <button className={"side-tab" + (sideTab === "copilot" ? " active" : "")} onClick={() => setSideTab("copilot")}>
                <Icon name="sparkles" size={15} /> Copilot
              </button>
              <button className="icon-btn mobile-only side-close" onClick={() => setSidebarOpen(false)} title="بستن">
                <Icon name="x" size={16} />
              </button>
            </div>
            <div className="side-body">
              {sideTab === "inspector" ? (
                <div className="inspector-host">
                  {selectedNodes.length > 1 && (
                    <div className="multi-hint">
                      <Icon name="layers" size={15} />
                      <span>
                        {selectedNodes.length} بلوک انتخاب شده است. برای ویرایش، یک بلوک را انتخاب کنید یا از Ctrl+D برای کپی و Delete برای حذف
                        استفاده کنید.
                      </span>
                    </div>
                  )}
                  <Inspector
                    node={singleNode}
                    spec={singleSpec}
                    specs={specs}
                    categories={catalog.categories}
                    workflow={workflow}
                    mode={mode}
                    issues={nodeIssues}
                    description={project.description || ""}
                    onChangeDescription={changeDescription}
                    onChangeNode={updateSelectedNode}
                    onDeleteNode={deleteSelection}
                    onDuplicateNode={duplicateSelection}
                    onChangeVarDefs={changeVarDefs}
                    onOpenSubflows={() => setModal("subflows")}
                    onClose={() => setSidebarOpen(false)}
                    showClose={isMobile}
                    onAutoSaveAnswer={autoSaveAnswer}
                  />
                </div>
              ) : (
                <Copilot
                  projectId={project.id}
                  aiConfigured={me.ai_configured}
                  onApplyWorkflow={applyCopilotWorkflow}
                  onClose={() => setSidebarOpen(false)}
                  showClose={isMobile}
                  selectedNode={singleNode}
                  selectedSpec={singleSpec}
                  workflow={workflow}
                  validation={validation}
                />
              )}
            </div>
          </aside>
        )}
      </div>

      {isMobile && moreOpen && (
        <MoreSheet
          onClose={() => setMoreOpen(false)}
          mode={mode}
          theme={theme}
          onToggleTheme={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
          onModeChange={setMode}
          canUndo={canUndo}
          canRedo={canRedo}
          onUndo={undo}
          onRedo={redo}
          errorsCount={errorsCount}
          warningsCount={warningsCount}
          onOpenTab={(t) => openBottom(t)}
          onLiveTest={() => {
            setMoreOpen(false);
            openLiveTest();
          }}
          onProjects={() => {
            setMoreOpen(false);
            openProjects("projects");
          }}
          onPublish={() => {
            setMoreOpen(false);
            openPublish();
          }}
        />
      )}

      {isMobile && (
        <nav className="mobile-nav" aria-label="ناوبری استودیو">
          <button className={libraryOpen ? "active" : ""} onClick={toggleLibrary} aria-pressed={libraryOpen}>
            <Icon name="layers" size={20} />
            <span>بلوک‌ها</span>
          </button>
          <button className={sidebarOpen && sideTab === "inspector" ? "active" : ""} onClick={toggleSidebar} aria-pressed={sidebarOpen && sideTab === "inspector"}>
            <Icon name="sliders" size={20} />
            <span>تنظیمات</span>
          </button>
          <button
            className={sidebarOpen && sideTab === "copilot" ? "active" : ""}
            onClick={() => {
              if (sidebarOpen && sideTab === "copilot") setSidebarOpen(false);
              else openCopilot();
            }}
            aria-pressed={sidebarOpen && sideTab === "copilot"}
          >
            <Icon name="sparkles" size={20} />
            <span>Copilot</span>
          </button>
          <button
            className={bottomOpen && bottomTab === "simulator" ? "active" : ""}
            onClick={() => {
              if (bottomOpen && bottomTab === "simulator") setBottomOpen(false);
              else openBottom("simulator");
            }}
            aria-pressed={bottomOpen && bottomTab === "simulator"}
          >
            <Icon name="eye" size={20} />
            <span>پیش‌نمایش</span>
          </button>
          <button className={moreOpen || (bottomOpen && bottomTab !== "simulator") ? "active" : ""} onClick={openMore} aria-pressed={moreOpen || (bottomOpen && bottomTab !== "simulator")}>
            <Icon name="grid" size={20} />
            <span>بیشتر</span>
          </button>
        </nav>
      )}

      {modal === "projects" && (
        <ProjectsModal
          initialTab={projectsTab}
          projects={projects}
          templates={templates}
          currentId={project.id}
          onClose={() => setModal(null)}
          onOpen={async (id) => {
            if (id !== project.id) await openProject(id);
            else setModal(null);
          }}
          onCreated={onProjectCreated}
          onDeleted={onProjectDeleted}
          onReload={reloadProjects}
        />
      )}
      {modal === "publish" && (
        <PublishModal
          project={project}
          initialBot={project.bot}
          onClose={() => setModal(null)}
          onProjectUpdated={() => {
            refreshProject(false);
            setVersionsRefresh((v) => v + 1);
            setLogsRefresh((v) => v + 1);
          }}
          onNotify={notify}
        />
      )}
      {modal === "live" && (
        <LiveTestModal project={project} onClose={() => setModal(null)} onNotify={notify} />
      )}
      {modal === "subflows" && (
        <SubflowsModal workflow={workflow} onClose={() => setModal(null)} onSave={saveSubflows} />
      )}

      {toast && (
        <div className={"toast " + toast.kind}>
          <Icon name={toast.kind === "err" ? "alert-triangle" : "check-circle"} size={15} />
          <span>{toast.msg}</span>
        </div>
      )}
    </div>
  );
}
