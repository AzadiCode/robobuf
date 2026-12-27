import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { Icon } from "./icons";
import type { CopilotMode, Diff, Workflow } from "./types";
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
}: {
  projectId: string;
  aiConfigured: boolean;
  onApplyWorkflow: (workflow: Workflow, message: string) => void;
  onClose: () => void;
  showClose?: boolean;
}) {
  const [mode, setMode] = useState<CopilotMode>("build");
  const [request, setRequest] = useState("");
  const [items, setItems] = useState<ChatItem[]>([]);
  const [sending, setSending] = useState(false);
  const listRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [items, sending]);

  useEffect(() => {
    setItems([]);
    setRequest("");
  }, [projectId]);

  const send = async (text?: string) => {
    const value = (text ?? request).trim();
    if (!value || sending) return;
    setRequest("");
    setItems((cur) => [...cur, { role: "user", text: value }]);
    setSending(true);
    try {
      const res = await api.copilot(projectId, value, mode);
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
        </div>
        {showClose && (
          <button className="icon-btn mobile-only" onClick={onClose} title="بستن">
            <Icon name="x" size={16} />
          </button>
        )}
      </div>

      {!aiConfigured && (
        <div className="notice-box">
          <Icon name="info" size={15} />
          <div>
            <b>سرویس هوش مصنوعی تنظیم نشده است.</b>
            <p>
              برای فعال شدن Copilot، متغیرهای <code>AI_API_KEY</code>، <code>AI_MODEL</code> و (در صورت نیاز){" "}
              <code>AI_BASE_URL</code> را در تنظیمات سرور بگذارید. بقیه امکانات استودیو بدون آن کار می‌کنند.
            </p>
          </div>
        </div>
      )}

      <div className="copilot-chat" ref={listRef}>
        {items.length === 0 && (
          <div className="copilot-welcome">
            <div className="copilot-hero">
              <Icon name="wand" size={26} />
              <h4>چه رباتی بسازیم؟</h4>
              <p>
                درخواست خود را ساده بنویسید. Copilot فقط با بلوک‌های واقعی کتابخانه گردش‌کار می‌سازد، آن را اعتبارسنجی
                می‌کند و تغییرات را پس از تأیید شما اعمال می‌کند.
              </p>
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
              <Spinner label="در حال طراحی گردش‌کار..." />
            </div>
          </div>
        )}
      </div>

      <div className="copilot-compose">
        <div className="mode-chips">
          {MODES.map((m) => (
            <button
              key={m.value}
              className={"mode-chip" + (mode === m.value ? " active" : "")}
              onClick={() => setMode(m.value)}
              title={m.hint}
            >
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
        <div className="hint">هیچ تغییری بدون تأیید شما اعمال نمی‌شود. AI فقط ساختار معتبر پیشنهاد می‌دهد.</div>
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
          <small>{n.changed.includes("config") ? "تنظیمات" : ""} {n.changed.includes("title") ? "عنوان" : ""}</small>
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
