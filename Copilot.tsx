import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { Icon } from "./icons";
import type { CopilotMode, Diff, NodeSpec, Validation, Workflow, WFNode } from "./types";
import { Spinner } from "./ui";

type ChatItem =
  | { role: "user"; text: string }
  | {
      role: "assistant";
      text: string;
      questions?: string[];
      diff?: Diff;
      warnings?: string[];
      validation?: { errors: number; warnings: number; messages?: string[] };
      proposalId?: string | null;
      state?: "pending" | "applied" | "rejected" | "info" | "error" | "applying";
      rawStatus?: string;
    };

const MODES: { value: CopilotMode; label: string; hint: string }[] = [
  { value: "build", label: "ساخت", hint: "ساخت ربات جدید" },
  { value: "modify", label: "اصلاح", hint: "تغییر بخشی از ربات" },
  { value: "explain", label: "توضیح", hint: "توضیح گردش‌کار فعلی" },
  { value: "fix", label: "رفع خطا", hint: "برطرف کردن خطاهای اعتبارسنجی" },
];

const EXAMPLES = [
  "رباتی بساز که با /start سلام کند و دو دکمه «درباره ما» و «پشتیبانی» نشان دهد.",
  "به ربات فرم ثبت سفارش اضافه کن و سفارش را در یک جدول ذخیره کن.",
  "خطاهای اعتبارسنجی فعلی را پیدا و برطرف کن.",
];

export default function Copilot({
  projectId,
  aiConfigured,
  onApplyWorkflow,
  onClose,
  showClose,
  selectedNode,
  selectedSpec,
  workflow,
  validation,
}: {
  projectId: string;
  aiConfigured: boolean;
  onApplyWorkflow: (workflow: Workflow, message: string) => void;
  onClose: () => void;
  showClose?: boolean;
  selectedNode?: WFNode | null;
  selectedSpec?: NodeSpec | null;
  workflow?: Workflow;
  validation?: Validation | null;
}) {
  const [mode, setMode] = useState<CopilotMode>("build");
  const [request, setRequest] = useState("");
  const [items, setItems] = useState<ChatItem[]>([]);
  const [sending, setSending] = useState(false);
  const listRef = useRef<HTMLDivElement | null>(null);

  const errors = validation?.errors.length || 0;
  const warnings = validation?.warnings.length || 0;

  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [items, sending]);

  useEffect(() => {
    setItems([]);
    setRequest("");
  }, [projectId]);

  /** Add current canvas context so the assistant answers about this workflow, not a generic one. */
  const withContext = (text: string) => {
    const lines: string[] = [];
    if (selectedNode && selectedSpec) {
      const cfg = selectedNode.config || {};
      const cfgPreview = Object.entries(cfg)
        .filter(([, v]) => v !== "" && v !== null && v !== undefined && !(Array.isArray(v) && v.length === 0))
        .slice(0, 8)
        .map(([k, v]) => `${k}=${typeof v === "string" ? v : JSON.stringify(v)}`)
        .join("، ");
      lines.push(`بلوک انتخاب‌شده: «${selectedNode.title}» (type=${selectedNode.type}، ${selectedSpec.title})${cfgPreview ? ` | تنظیمات: ${cfgPreview}` : ""}`);
    }
    if (workflow) {
      lines.push(`اندازه گردش‌کار: ${workflow.nodes.length} بلوک، ${workflow.edges.length} اتصال، ${workflow.tables.length} جدول داده`);
    }
    if (validation) {
      lines.push(`اعتبارسنجی: ${errors} خطا، ${warnings} هشدار${validation.errors.length ? " | خطاها: " + validation.errors.slice(0, 4).map((e) => e.message).join("؛ ") : ""}`);
    }
    if (!lines.length) return { full: text, context: "" };
    const ctx = lines.join("\n");
    return { full: `[زمینه پروژه]\n${ctx}\n\n[درخواست کاربر]\n${text}`, context: ctx };
  };

  const send = async (text?: string, modeOverride?: CopilotMode) => {
    const value = (text ?? request).trim();
    if (!value || sending) return;
    const useMode = modeOverride || mode;
    if (modeOverride) setMode(modeOverride);
    setRequest("");
    setItems((cur) => [...cur, { role: "user", text: value }]);
    setSending(true);
    try {
      const { full } = withContext(value);
      const res = await api.copilot(projectId, full, useMode);
      setItems((cur) => [
        ...cur,
        {
          role: "assistant",
          text: res.message || (res.status === "no_changes" ? "تغییری لازم نیست." : "پیشنهاد آماده شد."),
          questions: res.questions,
          diff: res.diff,
          warnings: res.warnings,
          validation: res.validation,
          proposalId: res.proposal_id,
          rawStatus: res.status,
          state: res.status === "pending" ? "pending" : "info",
        },
      ]);
    } catch (e: any) {
      setItems((cur) => [...cur, { role: "assistant", text: e.message || "درخواست ناموفق بود.", state: "error" }]);
    } finally {
      setSending(false);
    }
  };

  const updateItem = (index: number, patch: Partial<Extract<ChatItem, { role: "assistant" }>>) => {
    setItems((cur) => cur.map((it, i) => (i === index && it.role === "assistant" ? { ...it, ...patch } : it)));
  };

  const apply = async (index: number, proposalId: string) => {
    updateItem(index, { state: "applying" });
    try {
      const res = await api.copilotApply(proposalId);
      updateItem(index, { state: "applied" });
      onApplyWorkflow(res.workflow, res.message || "تغییرات اعمال شد.");
    } catch (e: any) {
      updateItem(index, { state: "error", text: e.message || "اعمال تغییرات ناموفق بود." });
    }
  };

  const reject = async (index: number, proposalId: string) => {
    try {
      await api.copilotReject(proposalId);
      updateItem(index, { state: "rejected" });
    } catch (e: any) {
      updateItem(index, { state: "error", text: e.message || "رد پیشنهاد ناموفق بود." });
    }
  };

  return (
    <div className="copilot panel">
      <div className="panel-head">
        <div className="panel-title">
          <Icon name="sparkles" size={17} />
          <span>دستیار هوش مصنوعی</span>
          {aiConfigured && (
            <span className="chip ok" style={{ fontSize: 10, padding: "0 7px" }}>
              فعال
            </span>
          )}
        </div>
        {showClose && (
          <button className="icon-btn mobile-only" onClick={onClose} title="بستن">
            <Icon name="x" size={16} />
          </button>
        )}
      </div>

      {!aiConfigured && (
        <div className="notice-box" style={{ margin: "10px 11px 0" }}>
          <Icon name="info" size={15} />
          <div>
            <b>سرویس هوش مصنوعی تنظیم نشده است.</b>
            <p>
              برای فعال شدن Copilot، متغیرهای <code>AI_API_KEY</code>، <code>AI_MODEL</code> و (در صورت نیاز) <code>AI_BASE_URL</code> را در تنظیمات سرور بگذارید. بقیه امکانات استودیو بدون آن کار می‌کنند.
            </p>
          </div>
        </div>
      )}

      <div className="copilot-chat" ref={listRef}>
        {items.length === 0 && (
          <div className="copilot-welcome">
            <div className="copilot-hero">
              <span className="copilot-hero-icon">
                <Icon name="wand" size={22} />
              </span>
              <h4>چه چیزی بسازیم یا بهتر کنیم؟</h4>
              <p>درخواست خود را ساده بنویسید. Copilot فقط با بلوک‌های واقعی کتابخانه گردش‌کار می‌سازد، آن را اعتبارسنجی می‌کند و تغییرات را پس از تأیید شما اعمال می‌کند.</p>
              {(selectedNode || errors > 0) && (
                <div className="copilot-context">
                  {selectedNode && selectedSpec && (
                    <span className="ctx-chip">
                      <Icon name={selectedSpec.icon} size={11} /> بلوک انتخاب‌شده: {selectedNode.title}
                    </span>
                  )}
                  {errors > 0 && (
                    <span className="ctx-chip" style={{ color: "var(--err-text)", borderColor: "var(--err-line)" }}>
                      <Icon name="alert-triangle" size={11} /> {errors} خطا در گردش‌کار
                    </span>
                  )}
                  {workflow && (
                    <span className="ctx-chip">
                      <Icon name="boxes" size={11} /> {workflow.nodes.length} بلوک
                    </span>
                  )}
                </div>
              )}
            </div>
            <div className="copilot-quick">
              {selectedNode && (
                <button disabled={!aiConfigured} onClick={() => send("این بلوک چه کاری انجام می‌دهد و چه تنظیماتی برایش بهتر است؟ به زبان ساده توضیح بده.", "explain")}>
                  <Icon name="info" size={12} /> توضیح بلوک انتخاب‌شده
                </button>
              )}
              <button disabled={!aiConfigured} onClick={() => send("گردش‌کار فعلی را بررسی کن و پیشنهادهای ساده برای بهبود و ساده‌تر شدن آن بده.", "modify")}>
                <Icon name="sparkles" size={12} /> پیشنهاد بهبود
              </button>
              {errors > 0 && (
                <button disabled={!aiConfigured} onClick={() => send("خطاهای اعتبارسنجی فعلی را بررسی و رفع کن.", "fix")}>
                  <Icon name="bug" size={12} /> رفع خطاهای فعلی
                </button>
              )}
            </div>
            {EXAMPLES.map((ex, i) => (
              <button key={i} className="example-chip" onClick={() => setRequest(ex)} disabled={!aiConfigured}>
                {ex}
              </button>
            ))}
          </div>
        )}
        {items.map((item, i) => {
          if (item.role === "user") {
            return (
              <div key={i} className="copilot-msg user">
                <div className="copilot-bubble user">{item.text}</div>
              </div>
            );
          }
          return (
            <div key={i} className={"copilot-msg assistant" + (item.state === "error" ? " error" : "")}>
              <div className="copilot-bubble assistant">
                {(item.state === "applying" || item.state === "pending" || item.state === "applied" || item.state === "rejected") && (
                  <div className="copilot-badge">
                    <Icon name="sparkles" size={13} /> Copilot
                  </div>
                )}
                <div className="copilot-text">{item.text}</div>
                {item.questions && item.questions.length > 0 && (
                  <ul className="question-list">
                    {item.questions.map((q, qi) => (
                      <li key={qi}>{q}</li>
                    ))}
                  </ul>
                )}
                {item.diff && (item.diff.has_changes || item.state !== "info") && <DiffView diff={item.diff} />}
                {item.warnings && item.warnings.length > 0 && (
                  <div className="copilot-warnings">
                    {item.warnings.map((w, wi) => (
                      <div key={wi}>
                        <Icon name="info" size={12} /> {w}
                      </div>
                    ))}
                  </div>
                )}
                {item.validation && (item.state === "pending" || item.state === "applied") && (
                  <div className={"copilot-validation " + (item.validation.errors ? "err" : "ok")}>
                    <Icon name={item.validation.errors ? "alert-triangle" : "check-circle"} size={13} />
                    اعتبارسنجی نتیجه: {item.validation.errors} خطا، {item.validation.warnings} هشدار
                    {item.validation.messages && item.validation.messages.length > 0 && (
                      <ul>
                        {item.validation.messages.map((m, mi) => (
                          <li key={mi}>{m}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
                {item.state === "pending" && item.proposalId && (
                  <div className="copilot-actions">
                    <button className="btn primary small" onClick={() => apply(i, item.proposalId!)}>
                      <Icon name="check" size={14} /> تأیید و اعمال
                    </button>
                    <button className="btn ghost small" onClick={() => reject(i, item.proposalId!)}>
                      <Icon name="x" size={14} /> رد کردن
                    </button>
                  </div>
                )}
                {item.state === "applying" && (
                  <div className="copilot-actions">
                    <Spinner label="در حال اعمال..." />
                  </div>
                )}
                {item.state === "applied" && (
                  <div className="copilot-done ok">
                    <Icon name="check-circle" size={14} /> تغییرات روی پروژه اعمال و ذخیره شد.
                  </div>
                )}
                {item.state === "rejected" && (
                  <div className="copilot-done muted">
                    <Icon name="x" size={14} /> پیشنهاد رد شد؛ پروژه تغییری نکرد.
                  </div>
                )}
              </div>
            </div>
          );
        })}
        {sending && (
          <div className="copilot-msg assistant">
            <div className="copilot-bubble assistant">
              <Spinner label="در حال بررسی گردش‌کار..." />
            </div>
          </div>
        )}
      </div>

      <div className="copilot-compose">
        <div className="mode-chips">
          {MODES.map((m) => (
            <button key={m.value} className={"mode-chip" + (mode === m.value ? " active" : "")} onClick={() => setMode(m.value)} title={m.hint}>
              {m.label}
            </button>
          ))}
        </div>
        <div className="compose-row">
          <textarea
            className="inp"
            rows={2}
            value={request}
            onChange={(e) => setRequest(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) send();
            }}
            placeholder={aiConfigured ? "درخواست خود را بنویسید... (Ctrl+Enter برای ارسال)" : "ابتدا سرویس هوش مصنوعی را در سرور تنظیم کنید."}
          />
          <button className="btn primary" onClick={() => send()} disabled={sending || !request.trim() || !aiConfigured}>
            <Icon name={sending ? "loader" : "sparkles"} size={15} /> ارسال
          </button>
        </div>
        <div className="hint">Copilot از بلوک انتخاب‌شده و وضعیت گردش‌کار شما آگاه است. هیچ تغییری بدون تأیید شما اعمال نمی‌شود.</div>
      </div>
    </div>
  );
}

function DiffView({ diff }: { diff: Diff }) {
  const nothing =
    !diff.added_nodes.length &&
    !diff.removed_nodes.length &&
    !diff.modified_nodes.length &&
    !diff.added_edges.length &&
    !diff.removed_edges.length &&
    !diff.added_tables.length &&
    !diff.added_vars.length;
  if (nothing) {
    return (
      <div className="diff-box empty">
        <Icon name="info" size={13} /> بدون تغییر در گردش‌کار
      </div>
    );
  }
  return (
    <div className="diff-box">
      <div className="diff-title">تغییرات پیشنهادی</div>
      {diff.added_nodes.map((n) => (
        <div key={n.id} className="diff-line add">
          <span className="diff-tag">افزوده</span> {n.title}
          <code>{n.type}</code>
        </div>
      ))}
      {diff.modified_nodes.map((n) => (
        <div key={n.id} className="diff-line mod">
          <span className="diff-tag">اصلاح</span> {n.title}
          <small>
            {n.changed.includes("config") ? "تنظیمات" : ""} {n.changed.includes("title") ? "عنوان" : ""}
          </small>
        </div>
      ))}
      {diff.removed_nodes.map((n) => (
        <div key={n.id} className="diff-line del">
          <span className="diff-tag">حذف</span> {n.title}
        </div>
      ))}
      {(diff.added_edges.length > 0 || diff.removed_edges.length > 0) && (
        <div className="diff-line edge">
          <span className="diff-tag">اتصال</span> {diff.added_edges.length} اتصال جدید
          {diff.removed_edges.length > 0 ? `، ${diff.removed_edges.length} حذف` : ""}
        </div>
      )}
      {diff.added_tables.map((t) => (
        <div key={t.name} className="diff-line table">
          <span className="diff-tag">جدول</span> {t.label}
          <code>{t.name}</code>
        </div>
      ))}
      {diff.added_vars.map((v) => (
        <div key={v.name} className="diff-line var">
          <span className="diff-tag">متغیر</span> {v.name}
          <code>
            {v.scope}.{v.name}
          </code>
        </div>
      ))}
    </div>
  );
}
