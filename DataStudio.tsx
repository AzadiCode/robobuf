import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import { Icon } from "./icons";
import type { DataRecord, TableData, TableDef, TableField, TableInfo } from "./types";
import { Modal, Spinner } from "./ui";

const FIELD_TYPES: { value: TableField["type"]; label: string }[] = [
  { value: "text", label: "متن" },
  { value: "number", label: "عدد" },
  { value: "boolean", label: "درست/نادرست" },
  { value: "date", label: "تاریخ" },
];

type Props = {
  projectId: string;
  tablesVersion: number;
  onTablesChanged: () => void;
};

export default function DataStudio({ projectId, tablesVersion, onTablesChanged }: Props) {
  const [tables, setTables] = useState<TableInfo[]>([]);
  const [selected, setSelected] = useState<string>("");
  const [data, setData] = useState<TableData | null>(null);
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("created_at");
  const [order, setOrder] = useState("desc");
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [schemaEdit, setSchemaEdit] = useState<TableDef | null>(null);
  const [recordEdit, setRecordEdit] = useState<{ id?: string; data: Record<string, any> } | null>(null);
  const [saving, setSaving] = useState(false);
  const limit = 25;

  const loadTables = useCallback(async () => {
    try {
      const r = await api.tables(projectId);
      setTables(r.tables);
      setSelected((cur) => (r.tables.some((t) => t.name === cur) ? cur : r.tables[0]?.name || ""));
      setError(null);
    } catch (e: any) {
      setError(e.message);
    }
  }, [projectId]);

  useEffect(() => {
    loadTables();
  }, [loadTables, tablesVersion]);

  const currentTable = useMemo(() => tables.find((t) => t.name === selected) || null, [tables, selected]);

  const loadRecords = useCallback(async () => {
    if (!selected) {
      setData(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const r = await api.dataList(projectId, selected, { search, sort, order, limit, offset });
      setData(r);
    } catch (e: any) {
      setError(e.message);
      setData(null);
    } finally {
      setLoading(false);
    }
  }, [projectId, selected, search, sort, order, offset]);

  useEffect(() => {
    loadRecords();
  }, [loadRecords, tablesVersion]);

  useEffect(() => {
    setOffset(0);
    setSort("created_at");
  }, [selected]);

  const saveSchema = async () => {
    if (!schemaEdit) return;
    const name = schemaEdit.name.trim().toLowerCase().replace(/[^a-z0-9_]/g, "_");
    if (!name) {
      setError("نام جدول را با حروف انگلیسی وارد کنید.");
      return;
    }
    const fields = schemaEdit.fields
      .map((f) => ({ ...f, key: f.key.trim(), label: f.label.trim() || f.key.trim() }))
      .filter((f) => f.key);
    if (!fields.length) {
      setError("جدول باید حداقل یک فیلد داشته باشد.");
      return;
    }
    const next = tables.map(({ count: _c, ...t }) => t);
    const existing = next.findIndex((t) => t.name === (schemaEdit as any)._original || t.name === name);
    const clean: TableDef = { name, label: schemaEdit.label.trim() || name, fields };
    if (existing >= 0) next[existing] = clean;
    else next.push(clean);
    setSaving(true);
    try {
      await api.saveTables(projectId, next);
      setSchemaEdit(null);
      await loadTables();
      setSelected(name);
      onTablesChanged();
      setError(null);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  };

  const deleteTable = async (table: TableInfo) => {
    if (!window.confirm(`جدول «${table.label}» از تنظیمات حذف شود؟ (رکوردهای ذخیره‌شده حذف نمی‌شوند اما دیگر در دسترس نیستند)`)) return;
    const next = tables.filter((t) => t.name !== table.name).map(({ count: _c, ...t }) => t);
    try {
      await api.saveTables(projectId, next);
      await loadTables();
      onTablesChanged();
    } catch (e: any) {
      setError(e.message);
    }
  };

  const saveRecord = async () => {
    if (!recordEdit || !currentTable) return;
    setSaving(true);
    setError(null);
    try {
      if (recordEdit.id) await api.dataUpdate(projectId, currentTable.name, recordEdit.id, recordEdit.data);
      else await api.dataCreate(projectId, currentTable.name, recordEdit.data);
      setRecordEdit(null);
      await loadRecords();
      await loadTables();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  };

  const deleteRecord = async (rec: DataRecord) => {
    if (!currentTable || !window.confirm("این رکورد حذف شود؟")) return;
    try {
      await api.dataDelete(projectId, currentTable.name, rec.id);
      await loadRecords();
      await loadTables();
    } catch (e: any) {
      setError(e.message);
    }
  };

  const totalPages = data ? Math.max(1, Math.ceil(data.total / limit)) : 1;
  const page = Math.floor(offset / limit) + 1;

  return (
    <div className="data-studio">
      <div className="ds-side">
        <div className="panel-row">
          <b className="ds-side-title">جدول‌ها</b>
          <button
            className="btn ghost tiny"
            title="جدول جدید"
            onClick={() => setSchemaEdit({ name: "", label: "", fields: [{ key: "title", label: "عنوان", type: "text" }] })}
          >
            <Icon name="plus" size={13} /> جدید
          </button>
        </div>
        {tables.length === 0 && <div className="hint">هنوز جدولی نساخته‌اید.</div>}
        {tables.map((t) => (
          <div key={t.name} className={"ds-table-item" + (t.name === selected ? " active" : "")}>
            <button className="ds-table-main" onClick={() => setSelected(t.name)}>
              <Icon name="table" size={14} />
              <span className="ds-table-name">{t.label}</span>
              <span className="ds-table-count">{t.count}</span>
            </button>
            <button
              className="icon-btn tiny"
              title="ویرایش ساختار جدول"
              onClick={() => setSchemaEdit({ ...t, fields: t.fields.map((f) => ({ ...f })), ...({ _original: t.name } as any) })}
            >
              <Icon name="edit" size={13} />
            </button>
            <button className="icon-btn tiny danger" title="حذف جدول" onClick={() => deleteTable(t)}>
              <Icon name="trash" size={13} />
            </button>
          </div>
        ))}
      </div>

      <div className="ds-main">
        {error && (
          <div className="err-box">
            <Icon name="alert-triangle" size={14} /> <span>{error}</span>
          </div>
        )}
        {!currentTable ? (
          <div className="empty-note">
            <Icon name="data" size={30} />
            <h4>Data Studio</h4>
            <p>جدول بسازید تا بلوک‌های داده (ثبت، جست‌وجو، ویرایش) بتوانند اطلاعات را ذخیره کنند.</p>
            <button
              className="btn primary"
              onClick={() => setSchemaEdit({ name: "", label: "", fields: [{ key: "title", label: "عنوان", type: "text" }] })}
            >
              <Icon name="plus" size={14} /> ساخت اولین جدول
            </button>
          </div>
        ) : (
          <>
            <div className="ds-toolbar">
              <div className="ds-search">
                <Icon name="search" size={14} />
                <input
                  className="inp"
                  placeholder="جست‌وجو در رکوردها..."
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setOffset(0);
                  }}
                />
              </div>
              <select
                className="inp tiny"
                value={sort}
                onChange={(e) => {
                  setSort(e.target.value);
                  setOffset(0);
                }}
                title="مرتب‌سازی"
              >
                <option value="created_at">تاریخ ایجاد</option>
                {currentTable.fields.map((f) => (
                  <option key={f.key} value={f.key}>
                    {f.label}
                  </option>
                ))}
              </select>
              <select className="inp tiny" value={order} onChange={(e) => setOrder(e.target.value)} title="جهت مرتب‌سازی">
                <option value="desc">نزولی</option>
                <option value="asc">صعودی</option>
              </select>
              <button className="icon-btn" onClick={loadRecords} title="به‌روزرسانی">
                <Icon name="refresh-cw" size={15} />
              </button>
              <button
                className="btn primary small"
                onClick={() => {
                  const init: Record<string, any> = {};
                  currentTable.fields.forEach((f) => (init[f.key] = f.type === "boolean" ? false : ""));
                  setRecordEdit({ data: init });
                }}
              >
                <Icon name="plus" size={13} /> رکورد جدید
              </button>
            </div>

            <div className="ds-table-wrap">
              {loading ? (
                <Spinner label="در حال بارگذاری رکوردها..." />
              ) : !data || data.records.length === 0 ? (
                <div className="empty-note small">
                  <Icon name="folder" size={22} />
                  <p>رکوردی پیدا نشد. کاربران ربات یا شما می‌توانید رکورد ثبت کنید.</p>
                </div>
              ) : (
                <table className="records-table">
                  <thead>
                    <tr>
                      <th>شناسه</th>
                      {currentTable.fields.map((f) => (
                        <th key={f.key}>{f.label}</th>
                      ))}
                      <th>ایجاد</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.records.map((rec) => (
                      <tr key={rec.id}>
                        <td>
                          <code>{rec.id}</code>
                        </td>
                        {currentTable.fields.map((f) => (
                          <td key={f.key}>{formatCell(rec.data[f.key])}</td>
                        ))}
                        <td className="hint">{rec.created_at ? new Date(rec.created_at).toLocaleString("fa-IR") : ""}</td>
                        <td className="row-actions">
                          <button
                            className="icon-btn tiny"
                            title="ویرایش رکورد"
                            onClick={() => {
                              const init: Record<string, any> = {};
                              currentTable.fields.forEach((f) => (init[f.key] = rec.data[f.key] ?? (f.type === "boolean" ? false : "")));
                              setRecordEdit({ id: rec.id, data: init });
                            }}
                          >
                            <Icon name="edit" size={13} />
                          </button>
                          <button className="icon-btn tiny danger" title="حذف رکورد" onClick={() => deleteRecord(rec)}>
                            <Icon name="trash" size={13} />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
            <div className="ds-foot">
              <span className="hint">
                {data ? `${data.total} رکورد • صفحه ${page} از ${totalPages}` : ""}
              </span>
              <div className="tool-group">
                <button className="btn ghost tiny" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))}>
                  <Icon name="chevron-right" size={13} /> قبلی
                </button>
                <button className="btn ghost tiny" disabled={!data || offset + limit >= data.total} onClick={() => setOffset(offset + limit)}>
                  بعدی <Icon name="chevron-left" size={13} />
                </button>
              </div>
            </div>
          </>
        )}
      </div>

      {schemaEdit && (
        <Modal
          title={(schemaEdit as any)._original ? "ویرایش ساختار جدول" : "جدول جدید"}
          icon="table"
          onClose={() => setSchemaEdit(null)}
          footer={
            <>
              <button className="btn ghost" onClick={() => setSchemaEdit(null)}>
                انصراف
              </button>
              <button className="btn primary" onClick={saveSchema} disabled={saving}>
                <Icon name={saving ? "loader" : "save"} size={14} /> ذخیره جدول
              </button>
            </>
          }
        >
          <div className="field">
            <label className="field-label">نام فنی جدول (انگلیسی)</label>
            <input
              className="inp"
              dir="ltr"
              value={schemaEdit.name}
              disabled={!!(schemaEdit as any)._original}
              placeholder="مثلاً orders"
              onChange={(e) => setSchemaEdit({ ...schemaEdit, name: e.target.value })}
            />
          </div>
          <div className="field">
            <label className="field-label">عنوان نمایشی</label>
            <input
              className="inp"
              value={schemaEdit.label}
              placeholder="مثلاً سفارش‌ها"
              onChange={(e) => setSchemaEdit({ ...schemaEdit, label: e.target.value })}
            />
          </div>
          <div className="field">
            <label className="field-label">فیلدها</label>
            <div className="rows-editor">
              {schemaEdit.fields.map((f, i) => (
                <div key={i} className="form-field-line">
                  <input
                    className="inp narrow"
                    dir="ltr"
                    placeholder="کلید انگلیسی"
                    value={f.key}
                    onChange={(e) =>
                      setSchemaEdit({ ...schemaEdit, fields: schemaEdit.fields.map((x, j) => (j === i ? { ...x, key: e.target.value } : x)) })
                    }
                  />
                  <input
                    className="inp"
                    placeholder="عنوان"
                    value={f.label}
                    onChange={(e) =>
                      setSchemaEdit({ ...schemaEdit, fields: schemaEdit.fields.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)) })
                    }
                  />
                  <select
                    className="inp narrow"
                    value={f.type}
                    onChange={(e) =>
                      setSchemaEdit({
                        ...schemaEdit,
                        fields: schemaEdit.fields.map((x, j) => (j === i ? { ...x, type: e.target.value as any } : x)),
                      })
                    }
                  >
                    {FIELD_TYPES.map((t) => (
                      <option key={t.value} value={t.value}>
                        {t.label}
                      </option>
                    ))}
                  </select>
                  <button
                    className="icon-btn tiny danger"
                    title="حذف فیلد"
                    onClick={() => setSchemaEdit({ ...schemaEdit, fields: schemaEdit.fields.filter((_, j) => j !== i) })}
                  >
                    <Icon name="x" size={13} />
                  </button>
                </div>
              ))}
              <button
                className="btn ghost small"
                onClick={() =>
                  setSchemaEdit({
                    ...schemaEdit,
                    fields: [...schemaEdit.fields, { key: `field_${schemaEdit.fields.length + 1}`, label: "فیلد جدید", type: "text" }],
                  })
                }
              >
                <Icon name="plus" size={13} /> افزودن فیلد
              </button>
            </div>
          </div>
          <div className="hint">نام و کلید فیلدها با حروف انگلیسی باشند؛ بلوک‌های داده همین نام‌ها را استفاده می‌کنند.</div>
        </Modal>
      )}

      {recordEdit && currentTable && (
        <Modal
          title={recordEdit.id ? "ویرایش رکورد" : "رکورد جدید"}
          icon="plus-square"
          onClose={() => setRecordEdit(null)}
          footer={
            <>
              <button className="btn ghost" onClick={() => setRecordEdit(null)}>
                انصراف
              </button>
              <button className="btn primary" onClick={saveRecord} disabled={saving}>
                <Icon name={saving ? "loader" : "save"} size={14} /> ذخیره رکورد
              </button>
            </>
          }
        >
          {currentTable.fields.map((f) => (
            <div key={f.key} className="field">
              <label className="field-label">{f.label}</label>
              {f.type === "boolean" ? (
                <label className="check-label">
                  <input
                    type="checkbox"
                    checked={!!recordEdit.data[f.key]}
                    onChange={(e) => setRecordEdit({ ...recordEdit, data: { ...recordEdit.data, [f.key]: e.target.checked } })}
                  />
                  {recordEdit.data[f.key] ? "بله" : "خیر"}
                </label>
              ) : (
                <input
                  className="inp"
                  type={f.type === "number" ? "number" : "text"}
                  value={recordEdit.data[f.key] ?? ""}
                  onChange={(e) => setRecordEdit({ ...recordEdit, data: { ...recordEdit.data, [f.key]: e.target.value } })}
                />
              )}
            </div>
          ))}
        </Modal>
      )}
    </div>
  );
}

function formatCell(v: any): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "boolean") return v ? "بله" : "خیر";
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}
