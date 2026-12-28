import type {
  Catalog,
  CopilotMode,
  DataRecord,
  LogEntry,
  Me,
  Project,
  ProjectBrief,
  ProposalResult,
  SimEventPayload,
  SimResult,
  TableData,
  TableInfo,
  TemplateInfo,
  Validation,
  VersionInfo,
  Workflow,
} from "./types";

declare global {
  interface Window {
    Telegram?: any;
  }
}

export function initTelegram() {
  const w = window.Telegram?.WebApp;
  if (!w) return;
  try {
    w.ready();
    // Do not call expand(): it overrides Telegram Main Mini App compact mode.
    if (w.setHeaderColor) w.setHeaderColor("#0e1420");
    if (w.setBackgroundColor) w.setBackgroundColor("#0e1420");
  } catch {
    /* ignore */
  }
}

function authHeaders(): Record<string, string> {
  const w = window.Telegram?.WebApp;
  const initData: string = (w && w.initData) || "";
  if (initData) return { "X-Telegram-Init-Data": initData };
  let dev = "dev";
  try {
    dev = window.localStorage.getItem("tbs_dev_user") || "dev";
  } catch {
    /* ignore */
  }
  return { "X-Dev-User": dev };
}

async function req<T>(method: string, path: string, body?: any): Promise<T> {
  const headers: Record<string, string> = { ...authHeaders() };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("ارتباط با سرور برقرار نشد. اتصال اینترنت را بررسی کنید.");
  }
  const raw = await res.text();
  let data: any = null;
  if (raw) {
    try {
      data = JSON.parse(raw);
    } catch {
      data = null;
    }
  }
  if (!res.ok) {
    let detail = data?.detail;
    if (Array.isArray(detail)) detail = detail.map((d: any) => d.msg || "").join("، ");
    throw new Error(detail || `خطای سرور (HTTP ${res.status})`);
  }
  return data as T;
}

function query(params: Record<string, string | number | undefined | null>): string {
  const q = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && String(v) !== "") q.set(k, String(v));
  });
  const s = q.toString();
  return s ? `?${s}` : "";
}

export const api = {
  me: () => req<Me>("GET", "/api/auth/me"),
  catalog: () => req<Catalog>("GET", "/api/catalog"),
  templates: () => req<{ templates: TemplateInfo[] }>("GET", "/api/templates"),
  health: () => req<any>("GET", "/api/health"),

  listProjects: () => req<{ projects: ProjectBrief[] }>("GET", "/api/projects"),
  createProject: (payload: { name?: string; template_id?: string; workflow?: Workflow }) =>
    req<{ project: Project }>("POST", "/api/projects", payload),
  getProject: (pid: string) => req<{ project: Project }>("GET", `/api/projects/${pid}`),
  saveProject: (pid: string, payload: { name?: string; description?: string; workflow?: Workflow }) =>
    req<{ project: Project }>("PUT", `/api/projects/${pid}`, payload),
  deleteProject: (pid: string) => req<{ deleted: boolean }>("DELETE", `/api/projects/${pid}`),
  validate: (pid: string, workflow?: Workflow) =>
    req<Validation>("POST", `/api/projects/${pid}/validate`, workflow ? { workflow } : {}),

  simulate: (pid: string, payload: SimEventPayload) =>
    req<SimResult>("POST", `/api/projects/${pid}/simulate`, payload),
  resumeSim: (pid: string, payload: Record<string, any>) =>
    req<SimResult>("POST", `/api/projects/${pid}/simulate/resume`, payload),
  resetSim: (pid: string) => req<{ ok: boolean }>("POST", `/api/projects/${pid}/simulate/reset`, {}),
  liveTest: (pid: string, payload: Record<string, any>) =>
    req<{ status: string; transcript: any[]; error?: string; steps?: number; note?: string; wait?: any }>(
      "POST",
      `/api/projects/${pid}/live-test`,
      payload
    ),

  botStatus: (pid: string) => req<any>("GET", `/api/projects/${pid}/bot`),
  connectBot: (pid: string, token: string) => req<any>("POST", `/api/projects/${pid}/bot`, { token }),
  disconnectBot: (pid: string) => req<any>("DELETE", `/api/projects/${pid}/bot`),
  stopBot: (pid: string) => req<any>("POST", `/api/projects/${pid}/stop`, {}),
  publish: (pid: string, note: string) =>
    req<{ version: number; username: string; webhooks: { node_id: string; title: string; url: string; secret: string }[]; bot: any; versions: VersionInfo[] }>(
      "POST",
      `/api/projects/${pid}/publish`,
      { note }
    ),
  versions: (pid: string) => req<{ versions: VersionInfo[]; bot: any }>("GET", `/api/projects/${pid}/versions`),
  rollback: (pid: string, version: number) =>
    req<{ active_version: number; versions: VersionInfo[] }>("POST", `/api/projects/${pid}/rollback`, { version }),

  tables: (pid: string) => req<{ tables: TableInfo[] }>("GET", `/api/projects/${pid}/tables`),
  saveTables: (pid: string, tables: any[]) => req<{ tables: TableInfo[] }>("PUT", `/api/projects/${pid}/tables`, { tables }),
  dataList: (pid: string, table: string, params: Record<string, any> = {}) =>
    req<TableData>("GET", `/api/projects/${pid}/data/${encodeURIComponent(table)}${query(params)}`),
  dataCreate: (pid: string, table: string, data: Record<string, any>) =>
    req<{ record: DataRecord }>("POST", `/api/projects/${pid}/data/${encodeURIComponent(table)}`, { data }),
  dataUpdate: (pid: string, table: string, rid: string, data: Record<string, any>) =>
    req<{ record: DataRecord }>("PUT", `/api/projects/${pid}/data/${encodeURIComponent(table)}/${rid}`, { data }),
  dataDelete: (pid: string, table: string, rid: string) =>
    req<{ deleted: boolean }>("DELETE", `/api/projects/${pid}/data/${encodeURIComponent(table)}/${rid}`),

  logs: (pid: string, limit = 80) => req<{ logs: LogEntry[] }>("GET", `/api/projects/${pid}/logs${query({ limit })}`),
  copilot: (pid: string, request: string, mode: CopilotMode) =>
    req<ProposalResult>("POST", `/api/projects/${pid}/copilot`, { request, mode }),
  copilotApply: (proposalId: string) =>
    req<{ workflow: Workflow; diff: any; warnings: string[]; message: string }>(
      "POST",
      `/api/copilot/proposals/${proposalId}/apply`,
      {}
    ),
  copilotReject: (proposalId: string) => req<{ ok: boolean }>("POST", `/api/copilot/proposals/${proposalId}/reject`, {}),
};
