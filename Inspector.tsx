import { useMemo, useRef, useState } from "react";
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
};

const COND_OPS = [
  { value: "eq", label: "برابر (=)" },
  { value: "neq", label: "نابرابر (≠)" },
  { value: "gt", label: "بزرگ‌تر (>)" },
  { value: "gte", label: "بزرگ‌تر یا مساوی (≥)" },
  { value: "lt", label: "کوچک‌تر (<)" },
  { value: "lte", label: "کوچک‌تر یا مساوی (≤)" },
  { value: "contains", label: "شامل" },
  { value: "not_contains", label: "شامل نباشد" },
  { value: "starts", label: "شروع‌شونده با" },
  { value: "ends", label: "پایان‌یافته با" },
  { value: "empty", label: "خالی باشد" },
  { value: "not_empty", label: "خالی نباشد" },
];

export function fieldVisible(field: FieldSpec, config: Record<string, any>): boolean {
  if (!field.show_if) return true;
  return Object.entries(field.show_if).every(([key, expected]) => {
    const actual = String(config[key] ?? "");
    if (Array.isArray(expected)) return expected.map(String).includes(actual);
    return actual === String(expected);
  });
}

function VarPicker({
  groups,
  onPick,
  onClose,
}: {
  groups: VarGroup[];
  onPick: (path: string) => void;
  onClose: () => void;
}) {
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
        <input
          ref={ref as any}
          className="inp"
          value={value}
          placeholder={placeholder}
          onChange={(e) => onChange(e.target.value)}
        />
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
            <input
              className="inp"
              placeholder={valPlaceholder}
              value={String(r.value ?? "")}
              onChange={(e) => set(rows.map((x, j) => (j === i ? { ...x, value: e.target.value } : x)))}
            />
          )}
        </RowShell>
      ))}
      <button type="button" className="btn ghost small" onClick={() => set([...rows, { key: "", value: "" }])}>
        <Icon name="plus" size={13} /> افزودن مورد
      </button>
    </div>
  );
}

function ConditionsEditor({ value, onChange, groups }: { value: any; onChange: (v: any) => void; groups: VarGroup[] }) {
  const rows: any[] = Array.isArray(value) ? value : [];
  const set = (next: any[]) => onChange(next);
  return (
    <div className="rows-editor">
      {rows.length === 0 && <div className="hint">هنوز شرطی اضافه نشده است.</div>}
      {rows.map((r, i) => (
        <div key={i} className="cond-row">
          <TemplateField
            small
            value={String(r.left ?? "")}
            groups={groups}
            placeholder="مقدار اول (مثلاً {{input}})"
            onChange={(v) => set(rows.map((x, j) => (j === i ? { ...x, left: v } : x)))}
          />
          <select
            className="inp"
            value={r.op || "eq"}
            onChange={(e) => set(rows.map((x, j) => (j === i ? { ...x, op: e.target.value } : x)))}
          >
            {COND_OPS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          {!["empty", "not_empty"].includes(r.op || "eq") && (
            <TemplateField
              small
              value={String(r.right ?? "")}
              groups={groups}
              placeholder="مقدار دوم"
              onChange={(v) => set(rows.map((x, j) => (j === i ? { ...x, right: v } : x)))}
            />
          )}
          <div className="cond-foot">
            <select
              className="inp"
              value={r.value_type || "auto"}
              onChange={(e) => set(rows.map((x, j) => (j === i ? { ...x, value_type: e.target.value } : x)))}
              title="نوع مقایسه"
            >
              <option value="auto">خودکار</option>
              <option value="text">متن</option>
              <option value="number">عدد</option>
              <option value="boolean">درست/نادرست</option>
            </select>
            <button type="button" className="icon-btn tiny danger" onClick={() => set(rows.filter((_, j) => j !== i))} title="حذف شرط">
              <Icon name="trash" size={13} />
            </button>
          </div>
        </div>
      ))}
      <button
        type="button"
        className="btn ghost small"
        onClick={() => set([...rows, { left: "", op: "eq", right: "", value_type: "auto" }])}
      >
        <Icon name="plus" size={13} /> افزودن شرط
      </button>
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
      {rows.length === 0 && <div className="hint">هنوز دکمه‌ای اضافه نشده است.</div>}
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
              <input
                className="inp"
                placeholder="متن دکمه"
                value={btn.text || ""}
                onChange={(e) => upd(ri, bi, { text: e.target.value })}
              />
              <select
                className="inp narrow"
                value={btn.action || "callback"}
                onChange={(e) => upd(ri, bi, { action: e.target.value as any })}
              >
                <option value="callback">کال‌بک</option>
                <option value="url">لینک</option>
              </select>
              <input
                className="inp"
                placeholder={btn.action === "url" ? "https://..." : "داده کال‌بک"}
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
      <button
        type="button"
        className="btn ghost small"
        onClick={() => set([...rows, [{ text: "دکمه", action: "callback", value: `btn_${rows.length + 1}` }]])}
      >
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
      {rows.map((r, i) => (
        <RowShell key={i} onRemove={() => set(rows.filter((_, j) => j !== i))}>
          <input
            className="inp"
            placeholder="برچسب (متن نمایشی)"
            value={r.label || ""}
            onChange={(e) => set(rows.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)))}
          />
          <input
            className="inp narrow"
            placeholder="مقدار"
            value={r.value || ""}
            onChange={(e) => set(rows.map((x, j) => (j === i ? { ...x, value: e.target.value } : x)))}
          />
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
      {rows.length === 0 && <div className="hint">هنوز فیلدی اضافه نشده است.</div>}
      {rows.map((r, i) => (
        <div key={i} className="form-field-row">
          <div className="form-field-line">
            <input
              className="inp narrow"
              placeholder="کلید انگلیسی"
              value={r.key || ""}
              onChange={(e) => set(rows.map((x, j) => (j === i ? { ...x, key: e.target.value } : x)))}
            />
            <input
              className="inp"
              placeholder="عنوان سؤال"
              value={r.label || ""}
              onChange={(e) => set(rows.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)))}
            />
          </div>
          <div className="form-field-line">
            <select
              className="inp narrow"
              value={r.type || "text"}
              onChange={(e) => set(rows.map((x, j) => (j === i ? { ...x, type: e.target.value } : x)))}
            >
              <option value="text">متن</option>
              <option value="number">عدد</option>
              <option value="email">ایمیل</option>
              <option value="phone">تلفن</option>
              <option value="file">فایل</option>
            </select>
            <label className="check-label">
              <input
                type="checkbox"
                checked={r.required !== false}
                onChange={(e) => set(rows.map((x, j) => (j === i ? { ...x, required: e.target.checked } : x)))}
              />
              اجباری
            </label>
            <button
              type="button"
              className="icon-btn tiny danger push-end"
              onClick={() => set(rows.filter((_, j) => j !== i))}
              title="حذف فیلد"
            >
              <Icon name="trash" size={13} />
            </button>
          </div>
        </div>
      ))}
      <button
        type="button"
        className="btn ghost small"
        onClick={() => set([...rows, { key: `field_${rows.length + 1}`, label: "فیلد جدید", type: "text", required: true }])}
      >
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
      {rows.map((row, i) => (
        <RowShell key={i} onRemove={() => set(rows.filter((_, j) => j !== i))}>
          <input
            className="inp"
            placeholder="متن دکمه‌ها با ویرگول: گزینه ۱، گزینه ۲"
            value={row.join("، ")}
            onChange={(e) =>
              set(rows.map((r, j) => (j === i ? e.target.value.split(/[,،]/).map((s) => s.trim()).filter(Boolean) : r)))
            }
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
    groups.push({ title: "ورودی کاربر", items: [{ label: "آخرین ورودی کاربر", path: "input" }] });
    const prefix: Record<string, string> = { execution: "vars", user: "user_vars", workflow: "workflow", global: "global" };
    const scopeTitle: Record<string, string> = { execution: "متغیر اجرا", user: "متغیر کاربر", workflow: "متغیر گردش‌کار", global: "متغیر سراسری" };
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
    if (outItems.length) groups.push({ title: "خروجی بلوک‌ها", items: outItems });
    return groups;
  }, [workflow, node?.id, props.specs]);

  if (!node || !spec) {
    return (
      <div className="inspector panel">
        <div className="panel-head">
          <div className="panel-title">
            <Icon name="settings" size={17} />
            <span>تنظیمات گردش‌کار</span>
          </div>
          {showClose && (
            <button className="icon-btn mobile-only" onClick={onClose} title="بستن">
              <Icon name="x" size={16} />
            </button>
          )}
        </div>
        <div className="inspector-body">
          <div className="empty-note">
            <Icon name="click" size={24} />
            <p>برای دیدن تنظیمات، یک بلوک روی بوم انتخاب کنید.</p>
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
                <select
                  className="inp tiny"
                  value={v.scope}
                  onChange={(e) => props.onChangeVarDefs(workflow.var_defs.map((x, j) => (j === i ? { ...x, scope: e.target.value } : x)))}
                >
                  <option value="user">کاربر</option>
                  <option value="workflow">گردش‌کار</option>
                  <option value="execution">اجرا</option>
                  <option value="global">سراسری</option>
                </select>
                <select
                  className="inp tiny"
                  value={v.type}
                  onChange={(e) => props.onChangeVarDefs(workflow.var_defs.map((x, j) => (j === i ? { ...x, type: e.target.value } : x)))}
                >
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
                <button
                  type="button"
                  className="icon-btn tiny danger"
                  title="حذف متغیر"
                  onClick={() => props.onChangeVarDefs(workflow.var_defs.filter((_, j) => j !== i))}
                >
                  <Icon name="x" size={13} />
                </button>
              </div>
            ))}
            <button
              type="button"
              className="btn ghost small"
              onClick={() =>
                props.onChangeVarDefs([
                  ...(workflow.var_defs || []),
                  { name: `var_${(workflow.var_defs || []).length + 1}`, type: "text", scope: "user", default: "" },
                ])
              }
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
            <span>{raw ? "بله" : "خیر"}</span>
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
        control = <ConditionsEditor value={value} onChange={(v) => setCfg(f.key, v)} groups={varGroups} />;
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

  return (
    <div className="inspector panel">
      <div className="panel-head">
        <div className="panel-title">
          <span className="node-icon" style={{ background: `${cat?.color || "#3b82f6"}22`, color: cat?.color || "#3b82f6" }}>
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
        <p className="node-desc">{spec.description}</p>
        {spec.requires && (
          <div className="requires-box">
            <Icon name="info" size={14} />
            <span>{spec.requires}</span>
          </div>
        )}
        <div className="field">
          <label className="field-label">عنوان بلوک</label>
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
        {advOpen && (
          <div className="advanced-section">
            {advancedFields.map(renderField)}
            {mode === "pro" && (
              <>
                <div className="field">
                  <label className="field-label">گروه (برای مرتب‌سازی بصری)</label>
                  <input
                    className="inp"
                    placeholder="مثلاً ثبت‌نام"
                    value={node.group || ""}
                    onChange={(e) => props.onChangeNode({ group: e.target.value })}
                  />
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
                        onChange={(e) =>
                          props.onChangeNode({ policy: { ...(node.policy || {}), retries: Number(e.target.value) } })
                        }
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
                        onChange={(e) =>
                          props.onChangeNode({ policy: { ...(node.policy || {}), timeout_ms: Number(e.target.value) } })
                        }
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
