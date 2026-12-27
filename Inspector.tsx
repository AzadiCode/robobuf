import { useEffect, useMemo, useRef, useState } from "react";
import type { ButtonRow, Category, EditorMode, FieldSpec, Issue, NodePolicy, NodeSpec, VarDef, Workflow, WFNode } from "./types";
import { Icon } from "./icons";

type VarGroup = { title: string; items: { label: string; path: string }[] };

type Props = {
  node: WFNode | null;
  spec: NodeSpec | null;
  specs: Map<string, NodeSpec>;
  categories: Category[];
  workflow: Workflow;
  mode: EditorMode;
  issues: Issue[];
  description: string;
  onChangeDescription: (v: string) => void;
  onChangeNode: (patch: { title?: string; config?: Record<string, any>; policy?: NodePolicy; group?: string }) => void;
  onDeleteNode: () => void;
  onDuplicateNode: () => void;
  onChangeVarDefs: (defs: VarDef[]) => void;
  onOpenSubflows: () => void;
  onClose: () => void;
  showClose?: boolean;
  onAutoSaveAnswer?: (nodeId: string, varName: string) => void;
};

const COND_OPS = [
  { value: "eq", label: "برابر باشد با" },
  { value: "neq", label: "برابر نباشد با" },
  { value: "gt", label: "بزرگ‌تر باشد از" },
  { value: "gte", label: "بزرگ‌تر یا مساوی باشد با" },
  { value: "lt", label: "کوچک‌تر باشد از" },
  { value: "lte", label: "کوچک‌تر یا مساوی باشد با" },
  { value: "contains", label: "شامل این متن باشد" },
  { value: "not_contains", label: "شامل این متن نباشد" },
  { value: "starts", label: "شروع شود با" },
  { value: "ends", label: "پایان یابد با" },
  { value: "empty", label: "خالی باشد" },
  { value: "not_empty", label: "خالی نباشد" },
];

/** Node types whose answer can be saved to a user variable with one click. */
const ANSWER_SOURCES: Record<string, { port: string; label: string }> = {
  input_text: { port: "text", label: "متن پاسخ" },
  wait_input: { port: "text", label: "متن پاسخ" },
  input_number: { port: "value", label: "عدد پاسخ" },
  input_file: { port: "file_id", label: "فایل ارسالی" },
  form: { port: "data", label: "اطلاعات فرم" },
  confirmation: { port: "confirmed", label: "تایید کاربر" },
  selection: { port: "value", label: "گزینه انتخابی" },
};

const FORM_PRESETS: { id: string; label: string; fields: any[] }[] = [
  {
    id: "register",
    label: "فرم ثبت‌نام",
    fields: [
      { key: "name", label: "نام و نام خانوادگی", type: "text", required: true },
      { key: "phone", label: "شماره تلفن", type: "phone", required: true },
      { key: "city", label: "شهر", type: "text", required: false },
      { key: "email", label: "ایمیل", type: "email", required: false },
    ],
  },
  {
    id: "order",
    label: "فرم ثبت سفارش",
    fields: [
      { key: "product", label: "نام محصول", type: "text", required: true },
      { key: "count", label: "تعداد", type: "number", required: true },
      { key: "address", label: "نشانی تحویل", type: "text", required: true },
      { key: "phone", label: "شماره تماس", type: "phone", required: true },
    ],
  },
  {
    id: "feedback",
    label: "فرم نظرسنجی",
    fields: [
      { key: "score", label: "امتیاز از ۱ تا ۵", type: "number", required: true },
      { key: "comment", label: "نظر شما", type: "text", required: false },
    ],
  },
];

export function fieldVisible(field: FieldSpec, config: Record<string, any>): boolean {
  if (!field.show_if) return true;
  return Object.entries(field.show_if).every(([key, expected]) => {
    const actual = String(config[key] ?? "");
    if (Array.isArray(expected)) return expected.map(String).includes(actual);
    return actual === String(expected);
  });
}

function VarPicker({ groups, onPick, onClose }: { groups: VarGroup[]; onPick: (path: string) => void; onClose: () => void }) {
  const [q, setQ] = useState("");
  const filtered = groups
    .map((g) => ({ ...g, items: g.items.filter((it) => !q || it.label.toLowerCase().includes(q.toLowerCase()) || it.path.toLowerCase().includes(q.toLowerCase())) }))
    .filter((g) => g.items.length);
  return (
    <>
      <div className="popover-backdrop" onClick={onClose} />
      <div className="var-picker" dir="rtl">
        <div className="var-picker-head">
          <Icon name="variable" size={14} />
          <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="جست‌وجوی متغیر..." />
        </div>
        <div className="var-picker-body">
          {filtered.length === 0 && <div className="empty-note small">متغیری پیدا نشد.</div>}
          {filtered.map((g) => (
            <div key={g.title} className="var-group">
              <div className="var-group-title">{g.title}</div>
              {g.items.map((it) => (
                <button key={it.path} className="var-item" onClick={() => onPick(it.path)} title={`{{${it.path}}}`}>
                  <span>{it.label}</span>
                  <code>{`{{${it.path}}}`}</code>
                </button>
              ))}
            </div>
          ))}
        </div>
      </div>
    </>
  );
}

function TemplateField({
  value,
  onChange,
  placeholder,
  multiline,
  groups,
  small,
}: {
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  multiline?: boolean;
  groups: VarGroup[];
  small?: boolean;
}) {
  const ref = useRef<HTMLInputElement | HTMLTextAreaElement | null>(null);
  const [open, setOpen] = useState(false);
  const insert = (path: string) => {
    const token = `{{${path}}}`;
    const el = ref.current;
    let next: string;
    if (el && document.activeElement === el && typeof el.selectionStart === "number") {
      const s = el.selectionStart;
      const e = el.selectionEnd ?? s;
      next = value.slice(0, s) + token + value.slice(e);
      const pos = s + token.length;
      window.setTimeout(() => {
        try {
          el.focus();
          el.setSelectionRange(pos, pos);
        } catch {
          /* ignore */
        }
      }, 0);
    } else {
      next = value + token;
    }
    onChange(next);
    setOpen(false);
  };
  return (
    <div className={"tpl-field" + (small ? " small" : "")}>
      {multiline ? (
        <textarea
          ref={ref as any}
          className="inp"
          rows={small ? 2 : 3}
          value={value}
          placeholder={placeholder}
          onChange={(e) => onChange(e.target.value)}
        />
      ) : (
        <input ref={ref as any} className="inp" value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
      )}
      <button type="button" className="fx-btn" title="درج متغیر" onClick={() => setOpen((o) => !o)}>
        ƒx
      </button>
      {open && <VarPicker groups={groups} onPick={insert} onClose={() => setOpen(false)} />}
    </div>
  );
}

function RowShell({ children, onRemove }: { children: React.ReactNode; onRemove: () => void }) {
  return (
    <div className="edit-row">
      <div className="edit-row-fields">{children}</div>
      <button type="button" className="icon-btn tiny danger" onClick={onRemove} title="حذف">
        <Icon name="x" size={13} />
      </button>
    </div>
  );
}

function KeyValueEditor({
  value,
  onChange,
  keyPlaceholder = "کلید",
  valPlaceholder = "مقدار یا {{...}}",
  groups,
}: {
  value: any;
  onChange: (v: any) => void;
  keyPlaceholder?: string;
  valPlaceholder?: string;
  groups?: VarGroup[];
}) {
  const rows: { key: string; value: string }[] = Array.isArray(value)
    ? value.map((r) => ({ key: String(r?.key ?? ""), value: r?.value ?? "" }))
    : Object.entries(value || {}).map(([k, v]) => ({ key: k, value: v as any }));
  const set = (next: { key: string; value: any }[]) => onChange(next);
  return (
    <div className="rows-editor">
      {rows.length === 0 && <div className="hint">موردی اضافه نشده است.</div>}
      {rows.map((r, i) => (
        <RowShell key={i} onRemove={() => set(rows.filter((_, j) => j !== i))}>
          <input
            className="inp narrow"
            placeholder={keyPlaceholder}
            value={r.key}
            onChange={(e) => set(rows.map((x, j) => (j === i ? { ...x, key: e.target.value } : x)))}
          />
          {groups ? (
            <TemplateField
              small
              value={String(r.value ?? "")}
              groups={groups}
              placeholder={valPlaceholder}
              onChange={(v) => set(rows.map((x, j) => (j === i ? { ...x, value: v } : x)))}
            />
          ) : (
            <input className="inp" placeholder={valPlaceholder} value={String(r.value ?? "")} onChange={(e) => set(rows.map((x, j) => (j === i ? { ...x, value: e.target.value } : x)))} />
          )}
        </RowShell>
      ))}
      <button type="button" className="btn ghost small" onClick={() => set([...rows, { key: "", value: "" }])}>
        <Icon name="plus" size={13} /> افزودن مورد
      </button>
    </div>
  );
}

/** Human-readable condition builder. Produces the same {left, op, right, value_type} shape the engine expects. */
function ConditionsEditor({ value, onChange, groups, pro }: { value: any; onChange: (v: any) => void; groups: VarGroup[]; pro: boolean }) {
  const rows: any[] = Array.isArray(value) ? value : [];
  const set = (next: any[]) => onChange(next);
  const known = useMemo(() => {
    const m = new Map<string, string>();
    groups.forEach((g) => g.items.forEach((it) => m.set(`{{${it.path}}}`, it.label)));
    return m;
  }, [groups]);
  const knownPaths = useMemo(() => Array.from(known.keys()), [known]);
  const [customRows, setCustomRows] = useState<Record<number, boolean>>({});

  const update = (i: number, patch: Record<string, any>) => set(rows.map((x, j) => (j === i ? { ...x, ...patch } : x)));

  return (
    <div className="cond-visual">
      {rows.length === 0 && (
        <div className="hint">
          هنوز شرطی اضافه نشده است. مثلاً: «آخرین پاسخ کاربر» <b>برابر باشد با</b> «بله». سپس خروجی «درست» یا «نادرست» را به بلوک بعدی وصل کنید.
        </div>
      )}
      {rows.map((r, i) => {
        const left = String(r.left ?? "");
        const isKnown = known.has(left) || (left === "" && false);
        const isCustom = customRows[i] || (!isKnown && left !== "");
        const op = r.op || "eq";
        const noRight = op === "empty" || op === "not_empty";
        return (
          <div key={i} className="cond-row">
            <div className="cond-foot" style={{ marginTop: 0 }}>
              <span className="cond-prefix">
                <span className="num">{i + 1}</span>
                اگر
              </span>
              <button type="button" className="icon-btn tiny danger push-end" onClick={() => set(rows.filter((_, j) => j !== i))} title="حذف شرط">
                <Icon name="trash" size={13} />
              </button>
            </div>
            <div className="cond-foot">
              <select
                className="inp"
                value={isCustom ? "__custom__" : left}
                onChange={(e) => {
                  const v = e.target.value;
                  if (v === "__custom__") {
                    setCustomRows((c) => ({ ...c, [i]: true }));
                    update(i, { left: "" });
                  } else {
                    setCustomRows((c) => ({ ...c, [i]: false }));
                    update(i, { left: v });
                  }
                }}
                title="مقدار اول شرط"
              >
                <option value="">— انتخاب مقدار —</option>
                {groups.map((g) => (
                  <optgroup key={g.title} label={g.title}>
                    {g.items.map((it) => (
                      <option key={it.path} value={`{{${it.path}}}`}>
                        {it.label}
                      </option>
                    ))}
                  </optgroup>
                ))}
                <option value="__custom__">مقدار دلخواه / عبارت…</option>
              </select>
            </div>
            {isCustom && (
              <TemplateField small value={left} groups={groups} placeholder="مثلاً {{input}} یا یک متن" onChange={(v) => update(i, { left: v })} />
            )}
            <div className="cond-foot">
              <select className="inp" value={op} onChange={(e) => update(i, { op: e.target.value })} title="عملگر مقایسه">
                {COND_OPS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </div>
            {!noRight && (
              <TemplateField small value={String(r.right ?? "")} groups={groups} placeholder="مقدار دوم (مثلاً بله یا {{user_vars.balance}})" onChange={(v) => update(i, { right: v })} />
            )}
            {pro && (
              <div className="cond-foot">
                <span className="cond-mode-label">نوع مقایسه:</span>
                <select className="inp tiny" value={r.value_type || "auto"} onChange={(e) => update(i, { value_type: e.target.value })} title="نوع مقایسه">
                  <option value="auto">خودکار</option>
                  <option value="text">متن</option>
                  <option value="number">عدد</option>
                  <option value="boolean">درست/نادرست</option>
                </select>
              </div>
            )}
          </div>
        );
      })}
      <div className="cond-mode-row">
        <button type="button" className="btn ghost small" onClick={() => set([...rows, { left: "", op: "eq", right: "", value_type: "auto" }])}>
          <Icon name="plus" size={13} /> افزودن شرط
        </button>
        {pro && knownPaths.length > 0 && rows.length > 0 && (
          <span className="cond-mode-label">مقادیر را از فهرست انتخاب کنید یا ƒx بزنید.</span>
        )}
      </div>
    </div>
  );
}

function ButtonsEditor({ value, onChange }: { value: any; onChange: (v: any) => void }) {
  const rows: ButtonRow[] = Array.isArray(value) ? value : [];
  const set = (next: ButtonRow[]) => onChange(next);
  const upd = (ri: number, bi: number, patch: Partial<ButtonRow[number]>) =>
    set(rows.map((row, r) => (r === ri ? row.map((b, i) => (i === bi ? { ...b, ...patch } : b)) : row)));
  const addBtn = (ri: number) =>
    set(rows.map((row, r) => (r === ri ? [...row, { text: "دکمه جدید", action: "callback" as const, value: `btn_${row.length + 1}` }] : row)));
  return (
    <div className="rows-editor">
      {rows.length === 0 && <div className="hint">هنوز دکمه‌ای اضافه نشده است. هر ردیف یک خط دکمه در تلگرام است.</div>}
      {rows.map((row, ri) => (
        <div key={ri} className="btn-row-card">
          <div className="btn-row-head">
            <span>ردیف {ri + 1}</span>
            <button type="button" className="icon-btn tiny danger" onClick={() => set(rows.filter((_, j) => j !== ri))} title="حذف ردیف">
              <Icon name="trash" size={13} />
            </button>
          </div>
          {row.map((btn, bi) => (
            <div key={bi} className="btn-item">
              <input className="inp" placeholder="متن دکمه" value={btn.text || ""} onChange={(e) => upd(ri, bi, { text: e.target.value })} />
              <select className="inp narrow" value={btn.action || "callback"} onChange={(e) => upd(ri, bi, { action: e.target.value as any })}>
                <option value="callback">کال‌بک</option>
                <option value="url">لینک</option>
              </select>
              <input
                className="inp"
                placeholder={btn.action === "url" ? "https://..." : "داده کال‌بک (مثلاً about)"}
                value={btn.value || ""}
                onChange={(e) => upd(ri, bi, { value: e.target.value })}
              />
              <button type="button" className="icon-btn tiny danger" onClick={() => set(rows.map((r, k) => (k === ri ? r.filter((_, j) => j !== bi) : r)))} title="حذف دکمه">
                <Icon name="x" size={13} />
              </button>
            </div>
          ))}
          <button type="button" className="btn ghost small" onClick={() => addBtn(ri)}>
            <Icon name="plus" size={13} /> دکمه در این ردیف
          </button>
        </div>
      ))}
      <button type="button" className="btn ghost small" onClick={() => set([...rows, [{ text: "دکمه", action: "callback", value: `btn_${rows.length + 1}` }]])}>
        <Icon name="plus" size={13} /> افزودن ردیف دکمه
      </button>
    </div>
  );
}

function OptionsEditor({ value, onChange }: { value: any; onChange: (v: any) => void }) {
  const rows: any[] = Array.isArray(value) ? value : [];
  const set = (next: any[]) => onChange(next);
  return (
    <div className="rows-editor">
      {rows.length === 0 && <div className="hint">هنوز گزینه‌ای اضافه نشده است.</div>}
      {rows.map((r, i) => (
        <RowShell key={i} onRemove={() => set(rows.filter((_, j) => j !== i))}>
          <input className="inp" placeholder="برچسب (متن نمایشی)" value={r.label || ""} onChange={(e) => set(rows.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)))} />
          <input className="inp narrow" placeholder="مقدار" value={r.value || ""} onChange={(e) => set(rows.map((x, j) => (j === i ? { ...x, value: e.target.value } : x)))} />
        </RowShell>
      ))}
      <button type="button" className="btn ghost small" onClick={() => set([...rows, { label: "گزینه جدید", value: `opt_${rows.length + 1}` }])}>
        <Icon name="plus" size={13} /> افزودن گزینه
      </button>
    </div>
  );
}

function FormFieldsEditor({ value, onChange }: { value: any; onChange: (v: any) => void }) {
  const rows: any[] = Array.isArray(value) ? value : [];
  const set = (next: any[]) => onChange(next);
  return (
    <div className="rows-editor">
      <div className="preset-row">
        {FORM_PRESETS.map((p) => (
          <button
            key={p.id}
            type="button"
            className="preset-chip"
            title="جایگزینی فیلدهای فعلی با این الگو"
            onClick={() => set(p.fields.map((f) => ({ ...f })))}
          >
            <Icon name="sparkles" size={11} /> {p.label}
          </button>
        ))}
      </div>
      {rows.length === 0 && <div className="hint">هنوز فیلدی اضافه نشده است. یک الگوی آماده انتخاب کنید یا فیلد دستی بسازید.</div>}
      {rows.map((r, i) => (
        <div key={i} className="form-field-row">
          <div className="form-field-line">
            <input
              className="inp"
              placeholder="عنوان سؤال (مثلاً نام و نام خانوادگی)"
              value={r.label || ""}
              onChange={(e) => set(rows.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)))}
            />
          </div>
          <div className="form-field-line">
            <input
              className="inp narrow"
              dir="ltr"
              placeholder="کلید انگلیسی"
              value={r.key || ""}
              onChange={(e) => set(rows.map((x, j) => (j === i ? { ...x, key: e.target.value } : x)))}
            />
            <select className="inp narrow" value={r.type || "text"} onChange={(e) => set(rows.map((x, j) => (j === i ? { ...x, type: e.target.value } : x)))}>
              <option value="text">متن</option>
              <option value="number">عدد</option>
              <option value="email">ایمیل</option>
              <option value="phone">تلفن</option>
              <option value="file">فایل</option>
            </select>
            <label className="check-label">
              <input type="checkbox" checked={r.required !== false} onChange={(e) => set(rows.map((x, j) => (j === i ? { ...x, required: e.target.checked } : x)))} />
              اجباری
            </label>
            <button type="button" className="icon-btn tiny danger push-end" onClick={() => set(rows.filter((_, j) => j !== i))} title="حذف فیلد">
              <Icon name="trash" size={13} />
            </button>
          </div>
        </div>
      ))}
      <button type="button" className="btn ghost small" onClick={() => set([...rows, { key: `field_${rows.length + 1}`, label: "فیلد جدید", type: "text", required: true }])}>
        <Icon name="plus" size={13} /> افزودن فیلد فرم
      </button>
    </div>
  );
}

function KeyboardEditor({ value, onChange }: { value: any; onChange: (v: any) => void }) {
  const rows: string[][] = Array.isArray(value)
    ? value.map((r) => (Array.isArray(r) ? r.map(String) : String(r).split(/[,،]/).map((s) => s.trim()).filter(Boolean)))
    : [];
  const set = (next: string[][]) => onChange(next);
  return (
    <div className="rows-editor">
      {rows.length === 0 && <div className="hint">هنوز ردیفی اضافه نشده است.</div>}
      {rows.map((row, i) => (
        <RowShell key={i} onRemove={() => set(rows.filter((_, j) => j !== i))}>
          <input
            className="inp"
            placeholder="متن دکمه‌ها با ویرگول: گزینه ۱، گزینه ۲"
            value={row.join("، ")}
            onChange={(e) => set(rows.map((r, j) => (j === i ? e.target.value.split(/[,،]/).map((s) => s.trim()).filter(Boolean) : r)))}
          />
        </RowShell>
      ))}
      <button type="button" className="btn ghost small" onClick={() => set([...rows, ["گزینه جدید"]])}>
        <Icon name="plus" size={13} /> افزودن ردیف
      </button>
    </div>
  );
}

export default function Inspector(props: Props) {
  const { node, spec, workflow, mode, issues, categories, onClose, showClose } = props;
  const [advOpen, setAdvOpen] = useState(mode === "pro");
  const [saveVar, setSaveVar] = useState("");
  const [savedVar, setSavedVar] = useState<string | null>(null);
  const [saveVarFor, setSaveVarFor] = useState<string | null>(null);
  const nodeKey = node ? node.id + ":" + node.type : "";
  useEffect(() => {
    setSavedVar(null);
    setSaveVar("");
    setSaveVarFor(nodeKey);
  }, [nodeKey]);
  const answerState = saveVarFor === nodeKey ? savedVar : null;
  const cat = spec ? categories.find((c) => c.id === spec.category) : undefined;

  const varGroups: VarGroup[] = useMemo(() => {
    const groups: VarGroup[] = [];
    groups.push({
      title: "اطلاعات کاربر",
      items: [
        { label: "نام کاربر", path: "user.first_name" },
        { label: "نام خانوادگی", path: "user.last_name" },
        { label: "نام کاربری", path: "user.username" },
        { label: "شناسه کاربر", path: "user.id" },
      ],
    });
    groups.push({ title: "پاسخ و ورودی کاربر", items: [{ label: "آخرین ورودی کاربر", path: "input" }, { label: "داده کلیک دکمه", path: "input.data" }] });
    const prefix: Record<string, string> = { execution: "vars", user: "user_vars", workflow: "workflow", global: "global" };
    const scopeTitle: Record<string, string> = { execution: "متغیر اجرا (موقت)", user: "متغیر کاربر (ذخیره دائمی)", workflow: "متغیر گردش‌کار", global: "متغیر سراسری" };
    (["execution", "user", "workflow", "global"] as const).forEach((scope) => {
      const items = (workflow.var_defs || [])
        .filter((v) => (v.scope || "user") === scope)
        .map((v) => ({ label: `${v.name} (${v.type})`, path: `${prefix[scope]}.${v.name}` }));
      if (items.length) groups.push({ title: scopeTitle[scope], items });
    });
    const outItems: { label: string; path: string }[] = [];
    workflow.nodes.forEach((n) => {
      if (n.id === node?.id) return;
      const s = props.specs.get(n.type);
      if (!s) return;
      s.outputs
        .filter((p) => p.kind === "data")
        .forEach((p) => outItems.push({ label: `${n.title} ← ${p.label}`, path: `out.${n.id}.${p.key}` }));
    });
    if (outItems.length) groups.push({ title: "خروجی بلوک‌های دیگر", items: outItems });
    return groups;
  }, [workflow, node?.id, props.specs]);

  if (!node || !spec) {
    return (
      <div className="inspector panel">
        <div className="panel-head">
          <div className="panel-title">
            <Icon name="sliders" size={17} />
            <span>گردش‌کار و پروژه</span>
          </div>
          {showClose && (
            <button className="icon-btn mobile-only" onClick={onClose} title="بستن">
              <Icon name="x" size={16} />
            </button>
          )}
        </div>
        <div className="inspector-body">
          <div className="empty-note" style={{ paddingTop: 18, paddingBottom: 18 }}>
            <span className="canvas-empty-art" style={{ width: 54, height: 54, borderRadius: 16, marginBottom: 2 }}>
              <Icon name="click" size={24} />
            </span>
            <h4>یک بلوک انتخاب کنید</h4>
            <p>برای دیدن و ویرایش تنظیمات، روی هر بلوک بوم بزنید. با دوبار کلیک هم می‌توانید بلوک‌ها را جابه‌جا کنید.</p>
          </div>

          <div className="section">
            <div className="section-title">
              <Icon name="info" size={14} /> درباره پروژه
            </div>
            <textarea
              className="inp"
              rows={2}
              placeholder="توضیح کوتاه پروژه (در انتشار به‌عنوان معرفی ربات ثبت می‌شود)"
              value={props.description}
              onChange={(e) => props.onChangeDescription(e.target.value)}
            />
          </div>

          <div className="section">
            <div className="section-title">
              <Icon name="variable" size={14} /> متغیرهای پروژه
            </div>
            <p className="hint">متغیرها را از فهرست ƒx در هر فیلد انتخاب کنید؛ نیازی به نوشتن مسیر فنی نیست.</p>
            {(workflow.var_defs || []).map((v, i) => (
              <div key={i} className="var-def-row">
                <input
                  className="inp narrow"
                  placeholder="نام متغیر"
                  value={v.name}
                  onChange={(e) => props.onChangeVarDefs(workflow.var_defs.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))}
                />
                <select className="inp tiny" value={v.scope} onChange={(e) => props.onChangeVarDefs(workflow.var_defs.map((x, j) => (j === i ? { ...x, scope: e.target.value } : x)))}>
                  <option value="user">کاربر</option>
                  <option value="workflow">گردش‌کار</option>
                  <option value="execution">اجرا</option>
                  <option value="global">سراسری</option>
                </select>
                <select className="inp tiny" value={v.type} onChange={(e) => props.onChangeVarDefs(workflow.var_defs.map((x, j) => (j === i ? { ...x, type: e.target.value } : x)))}>
                  <option value="text">متن</option>
                  <option value="number">عدد</option>
                  <option value="boolean">درست/نادرست</option>
                  <option value="date">تاریخ</option>
                  <option value="list">فهرست</option>
                  <option value="object">شیء</option>
                </select>
                <input
                  className="inp tiny"
                  placeholder="مقدار اولیه"
                  value={String(v.default ?? "")}
                  onChange={(e) => props.onChangeVarDefs(workflow.var_defs.map((x, j) => (j === i ? { ...x, default: e.target.value } : x)))}
                />
                <button type="button" className="icon-btn tiny danger" title="حذف متغیر" onClick={() => props.onChangeVarDefs(workflow.var_defs.filter((_, j) => j !== i))}>
                  <Icon name="x" size={13} />
                </button>
              </div>
            ))}
            <button
              type="button"
              className="btn ghost small"
              onClick={() => props.onChangeVarDefs([...(workflow.var_defs || []), { name: `var_${(workflow.var_defs || []).length + 1}`, type: "text", scope: "user", default: "" }])}
            >
              <Icon name="plus" size={13} /> متغیر جدید
            </button>
          </div>

          <div className="section">
            <div className="section-title">
              <Icon name="boxes" size={14} /> زیرگردش‌کارها
            </div>
            <p className="hint">برای استفاده مجدد از یک بخش از گراف در بلوک‌های «فراخوانی زیرگردش‌کار» یا «ماژول سفارشی».</p>
            <button type="button" className="btn ghost small" onClick={props.onOpenSubflows}>
              <Icon name="corner-up-left" size={13} /> مدیریت زیرگردش‌کارها ({(workflow.subflows || []).length})
            </button>
          </div>

          <div className="section">
            <div className="section-title">
              <Icon name="data" size={14} /> آمار سریع
            </div>
            <div className="quick-stats">
              <div>
                <b>{workflow.nodes.length}</b>
                <span>بلوک</span>
              </div>
              <div>
                <b>{workflow.edges.length}</b>
                <span>اتصال</span>
              </div>
              <div>
                <b>{workflow.tables.length}</b>
                <span>جدول داده</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  const cfg = node.config || {};
  const setCfg = (key: string, value: any) => props.onChangeNode({ config: { [key]: value } });
  const visibleFields = spec.fields.filter((f) => fieldVisible(f, cfg));
  const basicFields = visibleFields.filter((f) => !f.advanced);
  const advancedFields = visibleFields.filter((f) => f.advanced);
  const showAdvToggle = advancedFields.length > 0 || mode === "pro";
  const answerSource = ANSWER_SOURCES[node.type];

  const renderField = (f: FieldSpec) => {
    const raw = cfg[f.key] ?? f.default;
    const value = raw === undefined || raw === null ? "" : raw;
    let control: React.ReactNode = null;
    switch (f.type) {
      case "textarea":
      case "json":
        control = (
          <TemplateField
            multiline
            value={typeof value === "string" ? value : JSON.stringify(value, null, 2)}
            groups={varGroups}
            placeholder={f.placeholder}
            onChange={(v) => setCfg(f.key, v)}
          />
        );
        break;
      case "number":
        control = (
          <input
            className="inp"
            type="number"
            value={value === "" ? "" : Number(value)}
            min={f.min ?? undefined}
            max={f.max ?? undefined}
            placeholder={f.placeholder}
            onChange={(e) => setCfg(f.key, e.target.value === "" ? "" : Number(e.target.value))}
          />
        );
        break;
      case "boolean":
        control = (
          <label className="switch-row">
            <input type="checkbox" checked={!!raw} onChange={(e) => setCfg(f.key, e.target.checked)} />
            <span className="switch" />
            <span>{f.label}</span>
          </label>
        );
        break;
      case "select": {
        const options = f.options || [];
        const hasOption = options.some((o) => String(o.value) === String(value));
        control = (
          <select className="inp" value={String(value)} onChange={(e) => setCfg(f.key, e.target.value)}>
            {!hasOption && value !== "" && <option value={String(value)}>{String(value)}</option>}
            {options.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        );
        break;
      }
      case "table":
        control = (
          <select className="inp" value={String(value)} onChange={(e) => setCfg(f.key, e.target.value)}>
            <option value="">— انتخاب جدول —</option>
            {(workflow.tables || []).map((t) => (
              <option key={t.name} value={t.name}>
                {t.label} ({t.name})
              </option>
            ))}
          </select>
        );
        break;
      case "subflow":
        control = (
          <select className="inp" value={String(value)} onChange={(e) => setCfg(f.key, e.target.value)}>
            <option value="">— انتخاب زیرگردش‌کار —</option>
            {(workflow.subflows || []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        );
        break;
      case "keyvalue":
        control = <KeyValueEditor value={value} onChange={(v) => setCfg(f.key, v)} />;
        break;
      case "conditions":
        control = <ConditionsEditor value={value} onChange={(v) => setCfg(f.key, v)} groups={varGroups} pro={mode === "pro" || advOpen} />;
        break;
      case "buttons":
        control = <ButtonsEditor value={value} onChange={(v) => setCfg(f.key, v)} />;
        break;
      case "options":
        control = <OptionsEditor value={value} onChange={(v) => setCfg(f.key, v)} />;
        break;
      case "form_fields":
        control = <FormFieldsEditor value={value} onChange={(v) => setCfg(f.key, v)} />;
        break;
      case "keyboard":
        control = <KeyboardEditor value={value} onChange={(v) => setCfg(f.key, v)} />;
        break;
      default:
        control = (
          <TemplateField
            value={typeof value === "string" ? value : String(value)}
            groups={varGroups}
            placeholder={f.placeholder}
            onChange={(v) => setCfg(f.key, v)}
          />
        );
    }
    if (f.type === "boolean") {
      return (
        <div key={f.key} className="field">
          {control}
          {f.help && <div className="field-help">{f.help}</div>}
        </div>
      );
    }
    return (
      <div key={f.key} className="field">
        <label className="field-label">
          {f.label}
          {f.required && <span className="req">*</span>}
        </label>
        {control}
        {f.help && <div className="field-help">{f.help}</div>}
      </div>
    );
  };

  const color = cat?.color || "#5b8cff";

  return (
    <div className="inspector panel">
      <div className="panel-head">
        <div className="panel-title">
          <span className="node-icon" style={{ background: `${color}22`, color }}>
            <Icon name={spec.icon} size={16} />
          </span>
          <span>{spec.title}</span>
        </div>
        <div className="panel-actions">
          <button className="icon-btn tiny" onClick={props.onDuplicateNode} title="کپی بلوک (Ctrl+D)">
            <Icon name="copy" size={14} />
          </button>
          <button className="icon-btn tiny danger" onClick={props.onDeleteNode} title="حذف بلوک (Delete)">
            <Icon name="trash" size={14} />
          </button>
          {showClose && (
            <button className="icon-btn tiny mobile-only" onClick={onClose} title="بستن">
              <Icon name="x" size={15} />
            </button>
          )}
        </div>
      </div>
      <div className="inspector-body">
        {cat && (
          <span className="insp-cat" style={{ background: `${color}1f`, color }}>
            <Icon name={cat.icon} size={11} /> {cat.title}
          </span>
        )}
        <p className="node-desc">{spec.description}</p>
        {spec.requires && (
          <div className="requires-box">
            <Icon name="info" size={14} />
            <span>{spec.requires}</span>
          </div>
        )}
        <div className="field">
          <label className="field-label">عنوان روی بوم</label>
          <input className="inp" value={node.title} onChange={(e) => props.onChangeNode({ title: e.target.value })} />
        </div>
        {issues.length > 0 && (
          <div className="issue-box">
            {issues.map((it, i) => (
              <div key={i} className={"issue-line " + it.level}>
                <Icon name={it.level === "error" ? "alert-triangle" : "info"} size={13} />
                <span>{it.message}</span>
              </div>
            ))}
          </div>
        )}

        {answerSource && props.onAutoSaveAnswer && (
          <div className="smart-save">
            <div className="smart-save-head">
              <Icon name="sparkles" size={14} /> ذخیره خودکار پاسخ
            </div>
            {answerState ? (
              <div className="smart-save-done">
                <Icon name="check-circle" size={14} /> پاسخ در متغیر کاربر «{answerState}» ذخیره می‌شود.
              </div>
            ) : (
              <>
                <p>می‌خواهید {answerSource.label} کاربر به‌صورت خودکار در یک متغیر ذخیره شود؟ نام متغیر را وارد کنید؛ بلوک ذخیره‌سازی خودکار ساخته می‌شود.</p>
                <div className="smart-save-row">
                  <input
                    className="inp"
                    placeholder="نام متغیر، مثلاً full_name"
                    dir="ltr"
                    value={saveVar}
                    onChange={(e) => setSaveVar(e.target.value.replace(/[^a-zA-Z0-9_]/g, "_"))}
                  />
                  <button
                    type="button"
                    className="btn primary small"
                    disabled={!saveVar.trim()}
                    onClick={() => {
                      props.onAutoSaveAnswer?.(node.id, saveVar.trim());
                      setSavedVar(saveVar.trim());
                      setSaveVarFor(nodeKey);
                    }}
                  >
                    <Icon name="save" size={13} /> ذخیره خودکار
                  </button>
                </div>
              </>
            )}
          </div>
        )}

        {basicFields.length === 0 && <div className="hint">این بلوک تنظیمات دیگری لازم ندارد.</div>}
        {basicFields.map(renderField)}

        {showAdvToggle && (
          <div className="advanced-toggle">
            <button type="button" className="btn ghost small full" onClick={() => setAdvOpen((o) => !o)}>
              <Icon name={advOpen ? "chevron-up" : "chevron-down"} size={14} />
              تنظیمات پیشرفته {advancedFields.length ? `(${advancedFields.length})` : ""}
            </button>
          </div>
        )}
        {advOpen && (advancedFields.length > 0 || mode === "pro") && (
          <div className="advanced-section">
            {advancedFields.map(renderField)}
            {mode === "pro" && (
              <>
                <div className="field">
                  <label className="field-label">گروه (برای مرتب‌سازی بصری)</label>
                  <input className="inp" placeholder="مثلاً ثبت‌نام" value={node.group || ""} onChange={(e) => props.onChangeNode({ group: e.target.value })} />
                </div>
                <div className="field">
                  <label className="field-label">سیاست خطا و زمان (اختیاری)</label>
                  <div className="policy-row">
                    <label>
                      تلاش مجدد
                      <input
                        className="inp tiny"
                        type="number"
                        min={0}
                        max={3}
                        value={node.policy?.retries ?? 0}
                        onChange={(e) => props.onChangeNode({ policy: { ...(node.policy || {}), retries: Number(e.target.value) } })}
                      />
                    </label>
                    <label>
                      مهلت (میلی‌ثانیه)
                      <input
                        className="inp tiny"
                        type="number"
                        min={0}
                        max={120000}
                        step={1000}
                        value={node.policy?.timeout_ms ?? 0}
                        onChange={(e) => props.onChangeNode({ policy: { ...(node.policy || {}), timeout_ms: Number(e.target.value) } })}
                      />
                    </label>
                  </div>
                  <div className="field-help">0 = بدون تلاش مجدد و بدون مهلت سفارشی. برای اتصال مسیر خطا، از پورت «خطا» در حالت حرفه‌ای استفاده کنید.</div>
                </div>
              </>
            )}
          </div>
        )}
        <div className="node-id-line">
          شناسه بلوک: <code>{node.id}</code>
        </div>
      </div>
    </div>
  );
}
