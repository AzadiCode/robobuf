export type Button = { text: string; action?: "callback" | "url"; value?: string };
export type ButtonRow = Button[];

export type FieldSpec = {
  key: string;
  label: string;
  type: string;
  default: any;
  options?: { value: string; label: string }[];
  placeholder?: string;
  help?: string;
  required?: boolean;
  advanced?: boolean;
  show_if?: Record<string, any>;
  min?: number;
  max?: number;
};

export type PortSpec = {
  key: string;
  label: string;
  kind: "data" | "branch";
  data_type: string;
  desc?: string;
};

export type NodeSpec = {
  type: string;
  category: string;
  title: string;
  description: string;
  icon: string;
  fields: FieldSpec[];
  outputs: PortSpec[];
  inputs: PortSpec[];
  entry: boolean;
  advanced: boolean;
  requires: string;
  keywords: string;
  schema_version: number;
};

export type Category = { id: string; title: string; color: string; icon: string };
export type Catalog = { schema_version: number; categories: Category[]; nodes: NodeSpec[] };

export type NodePolicy = { retries?: number; timeout_ms?: number };
export type WFNode = {
  id: string;
  type: string;
  title: string;
  pos: { x: number; y: number };
  config: Record<string, any>;
  policy?: NodePolicy;
  group?: string;
  note?: string;
};
export type EdgeKind = "exec" | "conditional" | "data";
export type WFEdge = {
  id: string;
  source: string;
  sourceHandle: string;
  target: string;
  targetHandle: string;
  kind: EdgeKind;
};
export type Subflow = { id: string; name: string; entry_node_id: string };
export type TableField = { key: string; label: string; type: "text" | "number" | "boolean" | "date" };
export type TableDef = { name: string; label: string; fields: TableField[] };
export type VarDef = { name: string; type: string; scope: string; default: any };
export type Workflow = {
  version?: number;
  nodes: WFNode[];
  edges: WFEdge[];
  subflows: Subflow[];
  tables: TableDef[];
  var_defs: VarDef[];
};

export type Issue = {
  level: "error" | "warn";
  message: string;
  node_id?: string | null;
  field?: string | null;
  code?: string;
  edge_id?: string;
};
export type Validation = {
  ok: boolean;
  errors: Issue[];
  warnings: Issue[];
  summary: { errors: number; warnings: number; nodes: number; edges: number };
};

export type BotStatus = {
  connected: boolean;
  username?: string;
  active_version?: number;
  active_note?: string;
  owner_id?: string;
};

export type Project = {
  id: string;
  name: string;
  description: string;
  workflow: Workflow;
  created_at: string;
  updated_at: string;
  bot?: BotStatus;
  validation?: Validation;
};
export type ProjectBrief = {
  id: string;
  name: string;
  description: string;
  nodes: number;
  updated_at: string;
  created_at: string;
};

export type TranscriptEntry = {
  role: "bot" | "user" | "admin" | "system";
  type: string;
  text?: string;
  buttons?: ButtonRow[] | null;
  reply_keyboard?: string[][] | null;
  media_kind?: string;
  media?: any;
  message_id?: number | null;
  level?: string;
  extra?: any;
  count?: number;
  ts?: number;
  chat_id?: string;
};

export type WaitSpec = {
  kind: string;
  accept: string;
  node_id?: string;
  prompt?: string;
  message_id?: number | null;
  buttons?: ButtonRow[];
  options?: any[];
};

export type SimResult = {
  status: "completed" | "waiting" | "paused" | "failed" | "idle";
  transcript: TranscriptEntry[];
  wait?: WaitSpec | null;
  error?: string | null;
  message?: string | null;
  steps?: number;
  visited?: string[];
  vars?: Record<string, any>;
  outputs?: Record<string, any>;
  diagnostics?: Validation;
  tables?: Record<string, any[]>;
  sim_user?: Record<string, any>;
};

export type SimEventPayload = {
  event_type: string;
  command?: string;
  text?: string;
  callback_data?: string;
  chat_id?: string;
  args?: string;
};

export type VersionInfo = { no: number; note: string; active: boolean; created_at: string; nodes: number; edges: number };
export type TableInfo = TableDef & { count: number };
export type DataRecord = {
  id: string;
  data: Record<string, any>;
  created_by?: string;
  created_at: string;
  updated_at: string;
};
export type TableData = { records: DataRecord[]; total: number; limit: number; offset: number };
export type LogEntry = { id: string; level: string; message: string; data: any; created_at: string };
export type TemplateInfo = { id: string; name: string; icon: string; description: string };
export type TemplateDetail = TemplateInfo & { workflow?: Workflow };

export type Diff = {
  added_nodes: { id: string; type: string; title: string }[];
  removed_nodes: { id: string; type: string; title: string }[];
  modified_nodes: { id: string; type: string; title: string; changed: string[] }[];
  added_edges: WFEdge[];
  removed_edges: WFEdge[];
  added_tables: { name: string; label: string }[];
  added_vars: VarDef[];
  has_changes: boolean;
};

export type ProposalResult = {
  proposal_id: string | null;
  status: "pending" | "no_changes" | "needs_info";
  message: string;
  questions: string[];
  diff: Diff;
  warnings: string[];
  operations_count?: number;
  validation: { errors: number; warnings: number; messages?: string[] };
};

export type CopilotMode = "build" | "modify" | "explain" | "fix";
export type EditorMode = "simple" | "pro";
export type BottomTab = "simulator" | "diagnostics" | "data" | "versions" | "logs";
export type SideTab = "inspector" | "copilot";
export type Me = {
  id: string;
  first_name: string;
  username: string;
  dev: boolean;
  studio_bot: boolean;
  ai_configured: boolean;
  base_url: string;
  dev_auth: boolean;
  env: string;
};
